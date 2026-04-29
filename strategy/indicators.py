"""ATR utility — copied from trading_bot_v2 backtest/engine.py"""
import pandas as pd


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high  = df["High"]
    low   = df["Low"]
    close = df["Close"]
    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low  - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    return atr


def compute_ema(series: pd.Series, period: int) -> pd.Series:
    """Standard EMA."""
    return series.ewm(span=period, adjust=False).mean()
