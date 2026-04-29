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
