"""
Market data fetcher using Twelve Data only (no yfinance/synthetic fallbacks).
Supports 1d, 4h, 1h, 15min (m15) intervals.
"""
import logging
from datetime import datetime, timedelta
import pandas as pd

from config import (
    TWELVEDATA_API_KEY,
    TWELVEDATA_SYMBOLS,
    TWELVEDATA_INTERVALS,
    BACKTEST,
)
from .cache import _cache_path, _is_stale, _to_et

logger = logging.getLogger(__name__)


class DataFetchError(Exception):
    pass


def _fetch_twelvedata(
    symbol_key: str,
    interval: str,
    years: int,
) -> pd.DataFrame:
    """
    Fetches OHLCV from Twelve Data REST API.
    interval: "1d" | "4h" | "1h" | "m15"
    Raises DataFetchError on failure.
    """
    if not TWELVEDATA_API_KEY:
        raise DataFetchError("TWELVEDATA_API_KEY not set")

    try:
        from twelvedata import TDClient
    except ImportError as exc:
        raise DataFetchError("Run: pip install twelvedata") from exc

    td_symbol   = TWELVEDATA_SYMBOLS[symbol_key]
    td_interval = TWELVEDATA_INTERVALS[interval]

    # Twelve Data free tier: max 5000 data points per request
    outputsize = min(5000, {
        "1d":  int(years * 260),
        "4h":  int(years * 260 * 6),
        "1h":  int(years * 260 * 24),
        "m15": int(years * 260 * 24 * 4),
    }[interval])

    end_date   = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    start_date = (datetime.now() - timedelta(days=int(years * 365))).strftime("%Y-%m-%d %H:%M:%S")

    logger.info("Fetching %s %s from Twelve Data (outputsize=%d)", symbol_key, interval, outputsize)

    td = TDClient(apikey=TWELVEDATA_API_KEY)
    ts = td.time_series(
        symbol=td_symbol,
        interval=td_interval,
        outputsize=outputsize,
        start_date=start_date,
        end_date=end_date,
        timezone="America/New_York",
    )

    df = ts.as_pandas()

    if df is None or df.empty:
        raise DataFetchError(f"Twelve Data returned empty DataFrame for {symbol_key}/{interval}")

    # Twelve Data returns newest-first; reverse to oldest-first
    df = df.iloc[::-1].copy()

    # Normalise column names
    df.columns = [c.capitalize() for c in df.columns]
    rename = {"Open": "Open", "High": "High", "Low": "Low", "Close": "Close", "Volume": "Volume"}
    df = df.rename(columns=rename)
    for col in ["Open", "High", "Low", "Close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "Volume" in df.columns:
        df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce").fillna(0)
    else:
        df["Volume"] = 0.0

    df = _to_et(df)
    return df


def fetch_ohlcv(
    symbol_key: str,
    interval: str,
    years: int = 2,
    cache_dir: str = ".cache",
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Fetch and cache OHLCV for a single symbol/interval."""
    path = _cache_path(symbol_key, interval, years, cache_dir)

    if not force_refresh and not _is_stale(path):
        df = pd.read_parquet(path)
        logger.info("Loaded %s %s from cache (%d rows)", symbol_key, interval, len(df))
        return df

    df = _fetch_twelvedata(symbol_key, interval, years)
    df.to_parquet(path)
    logger.info("Cached %s %s (%d rows)", symbol_key, interval, len(df))
    return df


def fetch_all_timeframes(
    symbol_key: str,
    years: int = 2,
    cache_dir: str = ".cache",
    force_refresh: bool = False,
) -> dict:
    """Fetch daily, hourly, and 4h data for a symbol. Returns dict of DataFrames."""
    kwargs = dict(years=years, cache_dir=cache_dir, force_refresh=force_refresh)

    try:
        daily = fetch_ohlcv(symbol_key, "1d", **kwargs)
        hourly = fetch_ohlcv(symbol_key, "1h", **kwargs)
        h4 = fetch_ohlcv(symbol_key, "4h", **kwargs)
        return {"daily": daily, "hourly": hourly, "h4": h4}
    except DataFetchError as exc:
        logger.error("Data fetch failed for %s: %s", symbol_key, exc)
        raise


def fetch_multi_timeframe(
    symbol_key: str,
    years: int = 2,
    cache_dir: str = ".cache",
    force_refresh: bool = False,
) -> dict:
    """
    Fetch all four timeframes for intraday trading.
    Returns dict: {daily, h4, h1, m15}
    """
    kwargs = dict(years=years, cache_dir=cache_dir, force_refresh=force_refresh)

    try:
        daily = fetch_ohlcv(symbol_key, "1d", **kwargs)
        h4    = fetch_ohlcv(symbol_key, "4h", **kwargs)
        h1    = fetch_ohlcv(symbol_key, "1h", **kwargs)
        m15   = fetch_ohlcv(symbol_key, "m15", **kwargs)
        logger.info("Loaded all timeframes for %s: d=%d h4=%d h1=%d m15=%d",
                    symbol_key, len(daily), len(h4), len(h1), len(m15))
        return {"daily": daily, "h4": h4, "h1": h1, "m15": m15}
    except DataFetchError as exc:
        logger.error("Data fetch failed for %s: %s", symbol_key, exc)
        raise
