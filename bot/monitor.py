"""
SMC Bot market monitor.
No session filter — polls continuously, trades when SMC signals fire.
Structural invalidation: if CHoCH fires in opposite direction, close the trade.
"""
import asyncio
import logging
from datetime import datetime

import pandas as pd
import pytz

from config import ALL_SYMBOLS, STRATEGY, BACKTEST
from data.fetcher import fetch_all_timeframes
from strategy.structure import compute_swing_hl, detect_bos_choch
from strategy.fvg import detect_fvg
from strategy.order_blocks import detect_order_blocks
from strategy.liquidity import detect_liquidity_zones
from strategy.signals import detect_smc_signal

ET = pytz.timezone("America/New_York")
logger = logging.getLogger(__name__)


class MarketMonitor:
    def __init__(self, executor, wallet_address: str):
        self.executor       = executor
        self.wallet_address = wallet_address
        self.active_trades: dict = {}   # symbol_key -> trade info

    async def run(self):
        logger.info("SMC Monitor started. Polling every %ds.", STRATEGY["live_poll_seconds"])
        while True:
            now_et = datetime.now(ET)
            await self._scan_all_symbols(now_et)
            await self._monitor_open_positions(now_et)
            await asyncio.sleep(STRATEGY["live_poll_seconds"])

    async def _scan_all_symbols(self, now_et: datetime):
        for symbol_key in ALL_SYMBOLS:
            if symbol_key in self.active_trades:
                logger.debug("%s: already in trade, skipping signal scan.", symbol_key)
                continue
            try:
                await self._evaluate_symbol(symbol_key, now_et)
            except Exception as exc:
                logger.exception("Error scanning %s: %s", symbol_key, exc)

    async def _evaluate_symbol(self, symbol_key: str, now_et: datetime):
        price, is_open = await self.executor.get_current_price(symbol_key)
        if not is_open:
            logger.debug("%s market closed (SDK reports not open).", symbol_key)
            return

        # Fetch daily + H4
        frames = fetch_all_timeframes(
            symbol_key,
            years=BACKTEST["years"],
            cache_dir=BACKTEST["cache_dir"],
        )
        daily = frames["daily"]

        # ── SMC pipeline ──────────────────────────────────────────────────
        daily = compute_swing_hl(daily, lookback=STRATEGY["swing_lookback"])
        daily = detect_bos_choch(daily, lookback=STRATEGY["swing_lookback"])
        daily = detect_fvg(daily, min_gap_pips=STRATEGY["fvg_min_pips"])
        daily = detect_order_blocks(daily, max_bars=STRATEGY["ob_confluence_bars"])
        daily = detect_liquidity_zones(
            daily, swing_lookback=STRATEGY["swing_lookback"]
        )
        daily = detect_smc_signal(
            daily,
            atr_period=STRATEGY["atr_stop_period"],
            min_rr=STRATEGY["min_rr"],
            atr_stop_mult=STRATEGY["atr_stop_mult"],
            atr_target_mult=STRATEGY["atr_target_mult"],
        )

        # Latest bar signal
        sig = daily["signal_type"].iloc[-1]
        if sig is None or sig == "NONE":
            return

        entry   = float(daily["entry_price"].iloc[-1])
        stop    = float(daily["stop_price"].iloc[-1])
        target  = float(daily["target_price"].iloc[-1])
        rr      = float(daily["rr"].iloc[-1])
        conf    = int(daily["conf_level"].iloc[-1])
        direction = "LONG" if sig == "SMC_LONG" else "SHORT"

        if pd.isna(entry) or pd.isna(stop) or pd.isna(target):
            return

        logger.info(
            "SMC SIGNAL %s %s | dir=%s entry=%.5f sl=%.5f tp=%.5f RR=%.1f conf=%d",
            symbol_key, sig, direction, entry, stop, target, rr, conf,
        )

        result = await self.executor.place_trade(
            symbol_key=symbol_key,
            direction=direction,
            stop_price=stop,
            target_price=target,
            entry_price=entry,
        )

        self.active_trades[symbol_key] = {
            "pair_id":     result.get("pair_id", 0),
            "trade_index": result.get("trade_index", 0),
            "direction":   direction,
            "stop":        stop,
            "target":      target,
            "entry":       entry,
        }
        logger.info("Trade placed for %s: %s", symbol_key, result)

    async def _monitor_open_positions(self, now_et: datetime):
        if not self.active_trades:
            return
        try:
            open_trades = await self.executor.get_open_trades(self.wallet_address)
            open_ids = {(t.get("pair"), t.get("index")) for t in open_trades}
        except Exception as exc:
            logger.warning("Could not fetch open trades: %s", exc)
            return

        for sym, info in list(self.active_trades.items()):
            key = (info["pair_id"], info["trade_index"])
            if key not in open_ids:
                logger.info("%s trade closed on-chain (TP/SL hit).", sym)
                del self.active_trades[sym]
                continue

            # ── Structural invalidation check ─────────────────────────────
            try:
                frames = fetch_all_timeframes(
                    sym, years=1, cache_dir=BACKTEST["cache_dir"]
                )
                daily = frames["daily"]
                daily = compute_swing_hl(daily, lookback=STRATEGY["swing_lookback"])
                daily = detect_bos_choch(daily, lookback=STRATEGY["swing_lookback"])
                latest_choch = daily["choch"].iloc[-1]
                trade_dir    = info["direction"]

                # Opposite CHoCH = structural invalidation → close
                invalid_long  = trade_dir == "LONG"  and latest_choch == "bearish"
                invalid_short = trade_dir == "SHORT" and latest_choch == "bullish"

                if invalid_long or invalid_short:
                    logger.info(
                        "SMC invalidation: %s CHoCH while in %s — closing.",
                        latest_choch, trade_dir,
                    )
                    await self.executor.close_trade(
                        info["pair_id"], info["trade_index"]
                    )
                    del self.active_trades[sym]
            except Exception as exc:
                logger.warning(
                    "Could not check structural invalidation for %s: %s", sym, exc
                )
