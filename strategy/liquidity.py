"""
Liquidity zone detection.
Liquidity = stops collected above swing highs / below swing lows.
- Buy-Side Liquidity (BSL): price sweeps above recent swing high, then reverses bearish
- Sell-Side Liquidity (SSL): price sweeps below recent swing low, then reverses bullish
"""
import pandas as pd


def detect_liquidity_zones(
    df: pd.DataFrame,
    swing_lookback: int = 20,
    sweep_threshold_pips: float = 1.0,
) -> pd.DataFrame:
    """
    Adds columns:
        liq_type      : None | "BSL" | "SSL"
        liq_zone_top  : float
        liq_zone_bot  : float
    """
    df = df.copy()
    n = len(df)
    liq_type     = [None] * n
    liq_zone_top = [float("nan")] * n
    liq_zone_bot = [float("nan")] * n

    pip = 0.0001

    for i in range(swing_lookback, n):
        window_highs = df["High"].iloc[i - swing_lookback : i].values
        window_lows  = df["Low"].iloc[i - swing_lookback : i].values

        sw_high_val = window_highs.max()
        sw_low_val  = window_lows.min()

        curr_high  = df["High"].iloc[i]
        curr_low   = df["Low"].iloc[i]
        curr_close = df["Close"].iloc[i]

        # BSL: price sweeps above swing high then closes back below it
        if curr_high > sw_high_val + sweep_threshold_pips * pip:
            if curr_close < sw_high_val:
                liq_type[i]     = "BSL"
                liq_zone_top[i] = curr_high
                liq_zone_bot[i] = sw_high_val

        # SSL: price sweeps below swing low then closes back above it
        elif curr_low < sw_low_val - sweep_threshold_pips * pip:
            if curr_close > sw_low_val:
                liq_type[i]     = "SSL"
                liq_zone_top[i] = sw_low_val
                liq_zone_bot[i] = curr_low

    df["liq_type"]     = liq_type
    df["liq_zone_top"] = liq_zone_top
    df["liq_zone_bot"] = liq_zone_bot
    return df
