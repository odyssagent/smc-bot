"""Lightweight parquet cache helper — copied from trading_bot_v2 data module."""
import os
import hashlib
import pandas as pd
from datetime import datetime, timedelta


def _cache_path(symbol_key: str, interval: str, years: int, cache_dir: str) -> str:
    key = f"{symbol_key}_{interval}_{years}y"
    h = hashlib.md5(key.encode()).hexdigest()[:8]
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, f"{h}.parquet")


def _is_stale(path: str, max_age_hours: int = 24) -> bool:
    if not os.path.exists(path):
        return True
    age = datetime.utcnow() - datetime.utcfromtimestamp(os.path.getmtime(path))
    return age > timedelta(hours=max_age_hours)


def _to_et(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure index is tz-aware Eastern Time, sorted ascending, no NaN rows."""
    import pytz
    ET = pytz.timezone("America/New_York")
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df.index = df.index.tz_convert(ET)
    df = df.sort_index()
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    return df
