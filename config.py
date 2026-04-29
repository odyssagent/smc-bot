import os
from dotenv import load_dotenv
load_dotenv()

TWELVEDATA_API_KEY = os.getenv("TWELVEDATA_API_KEY", "")
TWELVEDATA_SYMBOLS = {"EURUSD": "EUR/USD", "GBPUSD": "GBP/USD"}
TWELVEDATA_INTERVALS = {"1d": "1day", "1h": "1h", "4h": "4h"}
OSTIUM_PAIR_INDICES = {"EURUSD": 2, "GBPUSD": 3}
OSTIUM_PRICE_FEEDS = {"EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD")}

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
