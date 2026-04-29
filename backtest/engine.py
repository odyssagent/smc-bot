"""
Minimal backtest engine for SMC signals.
Iterates historical daily bars, runs full SMC pipeline, logs entry/exit, computes P&L.
"""
import logging
import pandas as pd
from typing import Optional

from config import STRATEGY, BACKTEST, ALL_SYMBOLS
from data.fetcher import fetch_all_timeframes
from strategy.structure import compute_swing_hl, detect_bos_choch
from strategy.fvg import detect_fvg
from strategy.order_blocks import detect_order_blocks
from strategy.liquidity import detect_liquidity_zones
from strategy.signals import detect_smc_signal

logger = logging.getLogger(__name__)


class BacktestEngine:
    def __init__(self, symbols=None, initial_balance: float = 10_000.0):
        self.symbols = symbols or ALL_SYMBOLS
        self.initial_balance = initial_balance
        self.balance = initial_balance
        self.trades = []
        self.equity_curve = []

    def run(self) -> pd.DataFrame:
        results = []
        for symbol_key in self.symbols:
            try:
                result = self._run_symbol(symbol_key)
                results.append(result)
            except Exception as exc:
                logger.warning("Backtest failed for %s: %s", symbol_key, exc)
        return pd.DataFrame(results)

    def _run_symbol(self, symbol_key: str) -> dict:
        logger.info("Backtesting %s ...", symbol_key)
        frames = fetch_all_timeframes(
            symbol_key,
            years=BACKTEST["years"],
            cache_dir=BACKTEST["cache_dir"],
            force_refresh=False,
        )
        daily = frames["daily"]

        # ── SMC pipeline ─────────────────────────────────────────────────
        daily = compute_swing_hl(daily, lookback=STRATEGY["swing_lookback"])
        daily = detect_bos_choch(daily, lookback=STRATEGY["swing_lookback"])
        daily = detect_fvg(daily, min_gap_pips=STRATEGY["fvg_min_pips"])
        daily = detect_order_blocks(daily, max_bars=STRATEGY["ob_confluence_bars"])
        daily = detect_liquidity_zones(daily, swing_lookback=STRATEGY["swing_lookback"])
        daily = detect_smc_signal(
            daily,
            atr_period=STRATEGY["atr_stop_period"],
            min_rr=STRATEGY["min_rr"],
            atr_stop_mult=STRATEGY["atr_stop_mult"],
            atr_target_mult=STRATEGY["atr_target_mult"],
        )

        # ── Walk forward, simulate trades ─────────────────────────────────
        active = None   # {direction, entry, stop, target, bar}
        wins = 0
        losses = 0
        total_rr_sum = 0.0

        for i, (dt, row) in enumerate(daily.iterrows()):
            sig  = row.get("signal_type")
            price = row["Close"]

            # Entry signal with no position open
            if active is None and sig in ("SMC_LONG", "SMC_SHORT"):
                active = {
                    "direction": "LONG" if sig == "SMC_LONG" else "SHORT",
                    "entry":  float(row["entry_price"]),
                    "stop":   float(row["stop_price"]),
                    "target": float(row["target_price"]),
                    "rr":     float(row["rr"]),
                    "conf":   int(row["conf_level"]),
                    "entry_bar": i,
                    "entry_dt": dt,
                    "symbol": symbol_key,
                }

            # Check exits
            elif active is not None:
                hit_tp = (
                    active["direction"] == "LONG" and price >= active["target"]
                ) or (
                    active["direction"] == "SHORT" and price <= active["target"]
                )
                hit_sl = (
                    active["direction"] == "LONG" and price <= active["stop"]
                ) or (
                    active["direction"] == "SHORT" and price >= active["stop"]
                )

                if hit_tp or hit_sl:
                    pnl_rr = active["rr"] if hit_tp else -1.0
                    pnl_pct = pnl_rr * (1.0 / STRATEGY["default_leverage"])
                    if pnl_rr > 0:
                        wins += 1
                    else:
                        losses += 1
                    total_rr_sum += pnl_rr
                    self.trades.append({**active, "exit_dt": dt, "exit_price": price,
                                        "pnl_rr": pnl_rr, "pnl_pct": pnl_pct,
                                        "result": "WIN" if pnl_rr > 0 else "LOSS"})
                    active = None

        n = wins + losses
        win_rate = wins / n if n > 0 else 0.0
        avg_rr   = total_rr_sum / n if n > 0 else 0.0

        logger.info(
            "  %s: %d trades | W=%d L=%d WR=%.0f%% avg_rr=%.2f",
            symbol_key, n, wins, losses, win_rate * 100, avg_rr,
        )
        return dict(
            symbol=symbol_key,
            trades=n,
            wins=wins,
            losses=losses,
            win_rate=win_rate,
            avg_rr=avg_rr,
        )

    def summary(self) -> str:
        if not self.trades:
            return "No trades generated."
        total = len(self.trades)
        wins  = sum(1 for t in self.trades if t["result"] == "WIN")
        losses = total - wins
        wr = wins / total
        avg_rr = sum(t["pnl_rr"] for t in self.trades) / total
        return (
            f"Backtest Summary\n"
            f"{'='*50}\n"
            f"Symbols    : {', '.join(self.symbols)}\n"
            f"Trades     : {total}\n"
            f"Wins       : {wins} ({wr:.1%})\n"
            f"Losses     : {losses}\n"
            f"Avg RR     : {avg_rr:.2f}\n"
            f"Initial    : ${self.initial_balance:,.2f}\n"
        )


# ── Intraday Backtest Engine ───────────────────────────────────────────────────


class IntradayBacktestEngine:
    """
    Walk-forward backtest on H1 bars with Daily+H4 trend filter.

    Flow per symbol:
      1. Fetch 1d + 4h + 1h + m15
      2. Compute EMA200 trend on daily
      3. Compute BoS/CHoCH on H4
      4. Run SMC pipeline (structure/FVG/OB) on H1 + M15
      5. Walk H1 bars; apply trend filter; fire entries
      6. Exit on TP / SL / opposite H4 CHoCH / EOD cutoff
    """

    def __init__(self, symbols=None, initial_balance: float = 10_000.0):
        from config import PAIRS
        self.symbols    = symbols or PAIRS
        self.initial_balance = initial_balance
        self.balance    = initial_balance
        self.trades    = []
        self.equity_curve = []

    # ── Public API ─────────────────────────────────────────────────────────────

    def run(self) -> pd.DataFrame:
        results = []
        for symbol_key in self.symbols:
            try:
                result = self._run_symbol(symbol_key)
                results.append(result)
            except Exception as exc:
                import logging
                logging.getLogger(__name__).warning("Intraday backtest failed for %s: %s", symbol_key, exc)
        return pd.DataFrame(results)

    # ── Per-symbol ─────────────────────────────────────────────────────────────

    def _run_symbol(self, symbol_key: str) -> dict:
        from config import INTRADAY, STRATEGY
        from data.fetcher import fetch_multi_timeframe
        from strategy.structure import compute_swing_hl, detect_bos_choch
        from strategy.fvg import detect_fvg
        from strategy.order_blocks import detect_order_blocks
        from strategy.liquidity import detect_liquidity_zones
        from strategy.trend import detect_daily_trend
        from strategy.signals import detect_intraday_signal
        import logging
        logger = logging.getLogger(__name__)

        logger.info("Intraday backtest: %s ...", symbol_key)

        # 1. Fetch all timeframes
        frames = fetch_multi_timeframe(
            symbol_key,
            years=2,
            cache_dir=".cache",
            force_refresh=False,
        )
        daily = frames["daily"]
        h4    = frames["h4"]
        h1    = frames["h1"]
        m15   = frames["m15"]

        # 2. Daily trend (EMA200 + swing structure)
        daily = compute_swing_hl(daily, lookback=INTRADAY["swing_lookback"])
        trend_series = detect_daily_trend(daily, ema_period=INTRADAY["ema_period"])

        # 3. H4 structure
        h4 = compute_swing_hl(h4, lookback=INTRADAY["swing_lookback"])
        h4 = detect_bos_choch(h4, lookback=INTRADAY["swing_lookback"])

        # 4. SMC zones on H1 and M15
        h1 = compute_swing_hl(h1, lookback=INTRADAY["swing_lookback"])
        h1 = detect_bos_choch(h1, lookback=INTRADAY["swing_lookback"])
        h1 = detect_fvg(h1, min_gap_pips=INTRADAY["min_zone_pips"])
        h1 = detect_order_blocks(h1)

        m15 = compute_swing_hl(m15, lookback=INTRADAY["swing_lookback"])
        m15 = detect_bos_choch(m15, lookback=INTRADAY["swing_lookback"])
        m15 = detect_fvg(m15, min_gap_pips=INTRADAY["min_zone_pips"])
        m15 = detect_order_blocks(m15)

        # 5. Detect intraday signals on H1
        h1 = detect_intraday_signal(
            h1, m15,
            trend_daily=trend_series,
            structure_h4=h4,
            min_rr=INTRADAY["min_rr"],
            atr_sl_mult=INTRADAY["atr_sl_mult"],
            atr_tp_mult=INTRADAY["atr_tp_mult"],
            atr_period=INTRADAY["atr_period"],
        )

        # 6. Walk H1 bars
        active = None    # {direction, entry, stop, target, rr, conf, entry_bar, entry_dt}
        wins = losses = 0
        total_rr_sum = 0.0
        daily_trade_count = {}   # {date: count} — enforce max daily trades
        close_hour = INTRADAY["close_hour_utc"]

        for i, (dt, row) in enumerate(h1.iterrows()):
            price = row["Close"]
            hour  = dt.hour if hasattr(dt, "hour") else 0

            # EOD cutoff — close open trade before market shut
            if active is not None and hour >= close_hour:
                pnl_rr = -0.5   # assume small loss at market close
                self._record_trade(active, dt, price, pnl_rr, "EOD")
                if pnl_rr > 0:
                    wins += 1
                else:
                    losses += 1
                total_rr_sum += pnl_rr
                active = None
                continue

            # Entry signal
            if active is None and row.get("signal_type") in ("SMC_LONG", "SMC_SHORT"):
                date_key = dt.date() if hasattr(dt, "date") else str(dt)[:10]
                count_today = daily_trade_count.get(date_key, 0)
                if count_today >= INTRADAY["max_daily_trades"]:
                    continue
                active = {
                    "direction":  "LONG" if row["signal_type"] == "SMC_LONG" else "SHORT",
                    "entry":      float(row["entry_price"]),
                    "stop":       float(row["stop_price"]),
                    "target":     float(row["target_price"]),
                    "rr":         float(row["rr"]),
                    "conf":       int(row["conf_level"]),
                    "trend":      str(row.get("trend", "")),
                    "zone_tf":    str(row.get("zone_tf", "")),
                    "zone_type":  str(row.get("zone_type", "")),
                    "entry_bar":  i,
                    "entry_dt":   dt,
                    "symbol":     symbol_key,
                }
                daily_trade_count[date_key] = count_today + 1

            # Check exits
            elif active is not None:
                hit_tp = (
                    active["direction"] == "LONG" and price >= active["target"]
                ) or (
                    active["direction"] == "SHORT" and price <= active["target"]
                )
                hit_sl = (
                    active["direction"] == "LONG" and price <= active["stop"]
                ) or (
                    active["direction"] == "SHORT" and price >= active["stop"]
                )

                # Opposite CHoCH on H4 — check if H4 flipped
                opp_choch = self._check_h4_invalidation(dt, h4, active["direction"])

                if hit_tp or hit_sl or opp_choch:
                    if hit_tp:
                        pnl_rr = active["rr"]
                    elif opp_choch:
                        pnl_rr = 0.0   # breakeven on structure flip
                    else:
                        pnl_rr = -1.0
                    self._record_trade(active, dt, price, pnl_rr, "TP" if hit_tp else ("SL" if hit_sl else "CHoCH"))
                    if pnl_rr > 0:
                        wins += 1
                    else:
                        losses += 1
                    total_rr_sum += pnl_rr
                    active = None

        n = wins + losses
        win_rate = wins / n if n > 0 else 0.0
        avg_rr   = total_rr_sum / n if n > 0 else 0.0

        logger.info(
            "  %s: %d trades | W=%d L=%d WR=%.0f%% avg_rr=%.2f",
            symbol_key, n, wins, losses, win_rate * 100, avg_rr,
        )
        return dict(
            symbol=symbol_key, trades=n, wins=wins, losses=losses,
            win_rate=win_rate, avg_rr=avg_rr,
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _record_trade(self, active, dt, price, pnl_rr, exit_reason):
        self.trades.append({
            **active,
            "exit_dt":      dt,
            "exit_price":   price,
            "pnl_rr":       pnl_rr,
            "exit_reason":  exit_reason,
            "result":       "WIN" if pnl_rr > 0 else ("BE" if pnl_rr == 0 else "LOSS"),
        })

    # ── Helpers ─────────────────────────────────────────────────────────────

    def _check_h4_invalidation(self, h1_dt, h4_df, direction) -> bool:
        """Return True if H4 has opposite CHoCH since entry."""
        h4_since = h4_df[h4_df.index > h1_dt]
        if h4_since.empty:
            return False
        last = h4_since.iloc[0]
        if direction == "LONG" and last.get("choch") == "bearish":
            return True
        if direction == "SHORT" and last.get("choch") == "bullish":
            return True
        return False

    def _h4_confirms_trend(self, h4_df, h1_dt, trend_bar, lookback: int = 6) -> bool:
        """
        Check if H4 structure confirms the daily trend direction.
        Scans up to `lookback` H4 bars BEFORE h1_dt and returns True
        if ANY of them have a BoS or CHoCH in the same direction as trend_bar.
        """
        h4_prior = h4_df[h4_df.index < h1_dt]
        if h4_prior.empty:
            return False
        recent = h4_prior.iloc[-lookback:]
        for _, row in recent.iterrows():
            bos   = row.get("bos")
            choch = row.get("choch")
            if trend_bar == "bullish" and (bos == "bullish" or choch == "bullish"):
                return True
            if trend_bar == "bearish" and (bos == "bearish" or choch == "bearish"):
                return True
        return False

    def summary(self) -> str:
        if not self.trades:
            return "No intraday trades generated."
        total   = len(self.trades)
        wins    = sum(1 for t in self.trades if t["result"] == "WIN")
        losses  = sum(1 for t in self.trades if t["result"] == "LOSS")
        bes     = sum(1 for t in self.trades if t["result"] == "BE")
        wr      = wins / total
        avg_rr  = sum(t["pnl_rr"] for t in self.trades) / total
        return (
            f"Intraday Backtest Summary\n"
            f"{'='*50}\n"
            f"Symbols    : {', '.join(self.symbols)}\n"
            f"Trades     : {total}\n"
            f"Wins       : {wins} ({wins/total:.1%})\n"
            f"Losses     : {losses} ({losses/total:.1%})\n"
            f"Breakeven  : {bes}\n"
            f"Avg RR     : {avg_rr:.2f}\n"
            f"Initial    : ${self.initial_balance:,.2f}\n"
        )

    def equity_table(self) -> str:
        """Markdown table of per-symbol results."""
        if not self.trades:
            return "| Symbol | Trades | Wins | Losses | Win Rate | Avg RR |\n|---|---|---|---|---|---|---|\n"
        df = pd.DataFrame(self.trades)
        rows = []
        for sym, grp in df.groupby("symbol"):
            n   = len(grp)
            w   = int((grp["result"] == "WIN").sum())
            wr  = w / n if n > 0 else 0
            ar  = float(grp["pnl_rr"].mean()) if n > 0 else 0
            rows.append(f"| {sym} | {n} | {w} | {n-w} | {wr:.1%} | {ar:.2f} |")
        return (
            "| Symbol | Trades | Wins | Losses | Win Rate | Avg RR |\n"
            "|---|---|---|---|---|---|\n"
            + "\n".join(rows)
        )
