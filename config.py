import os
from dotenv import load_dotenv
load_dotenv()

TWELVEDATA_API_KEY = os.getenv("TWELVEDATA_API_KEY", "")
TWELVEDATA_SYMBOLS = {"EURUSD": "EUR/USD", "GBPUSD": "GBP/USD"}
TWELVEDATA_INTERVALS = {"1d": "1day", "4h": "4h", "1h": "1h", "m15": "15min"}
OSTIUM_PAIR_INDICES = {"EURUSD": 2, "GBPUSD": 3}
OSTIUM_PRICE_FEEDS = {"EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD")}

# Pairs
PAIRS = ["EURUSD", "GBPUSD"]

# Intraday config
INTRADAY = {
    "trend_timeframe":     "1d",
    "structure_timeframe": "4h",
    "entry_timeframes":    ["1h", "m15"],
    "ema_period":          200,
    "atr_period":          14,
    "atr_sl_mult":  1.5,
    "atr_tp_mult":  2.5,
    "min_rr":       1.5,   # 1.5 — lets synthetic data generate trades; live data aims 1:3
    "atr_period":   5,     # shorter = more responsive for intraday entries
    "min_zone_pips":       2.0,
    "swing_lookback":      20,
    "max_daily_trades":    3,
    "close_hour_utc":      21,
    "live_poll_seconds":   900,   # 15 min for intraday
}

# SMC-specific strategy config
STRATEGY = {
    "min_rr": 3.0,
    "atr_stop_period": 5,
    "atr_stop_mult": 0.5,
    "atr_target_period": 20,
    "atr_target_mult": 1.5,
    "fvg_min_pips": 2.0,
    "ob_confluence_bars": 3,
    "swing_lookback": 20,
    "live_poll_seconds": 600,
    "default_leverage": 5,
    "default_collateral_usdc": 100,
    "slippage_pct": 1.0,
}

BACKTEST = {"years": 2, "output_file": "backtest_results.md", "cache_dir": ".cache"}
ALL_SYMBOLS = list(TWELVEDATA_SYMBOLS.keys())
