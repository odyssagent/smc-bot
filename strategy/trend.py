"""
Daily trend detection — EMA200 position.

Simple and robust:
  - Price above EMA200 = bullish
  - Price below EMA200 = bearish
  - Otherwise = neutral

No complex swing-structure logic needed — the H4 BoS/CHoCH already
provides structure confirmation downstream.
"""
import pandas as pd
from .indicators import compute_ema


def detect_daily_trend(daily: pd.DataFrame, ema_period: int = 200) -> pd.Series:
    """
    Determine trend direction per daily bar.
    Bullish:  close > EMA
    Bearish: close < EMA
    Neutral: close == EMA (rare)

    Returns a pd.Series of "bullish" | "bearish" | "neutral".
    """
    close   = daily["Close"]
    ema_val = compute_ema(close, ema_period)

    above = close > ema_val
    below = close < ema_val

    trend_vals = ["neutral"] * len(daily)
    for i in range(ema_period, len(daily)):
        if above.iloc[i]:
            trend_vals[i] = "bullish"
        elif below.iloc[i]:
            trend_vals[i] = "bearish"

    return pd.Series(trend_vals, index=daily.index)


def get_latest_trend(daily: pd.DataFrame, ema_period: int = 200) -> str:
    """Return the most recent non-neutral trend direction."""
    trend = detect_daily_trend(daily, ema_period)
    recent = trend.dropna()
    if recent.empty:
        return "neutral"
    for val in reversed(recent):
        if val != "neutral":
            return val
    return "neutral"
