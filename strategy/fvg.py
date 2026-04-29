"""
Fair Value Gap (FVG) detection.
FVG = 3-bar imbalance: bar N body does not overlap bar N-2 body.
Bullish FVG: bar N Low > bar N-2 High  (gap up)
Bearish FVG: bar N High < bar N-2 Low  (gap down)
"""
import pandas as pd


def detect_fvg(df: pd.DataFrame, min_gap_pips: float = 2.0) -> pd.DataFrame:
    """
    Adds columns:
        fvg_type : None | "bullish" | "bearish"
        fvg_top  : float (top edge of the gap zone)
        fvg_bot  : float (bottom edge of the gap zone)
    """
    df = df.copy()
    n = len(df)
    fvg_type = [None] * n
    fvg_top  = [float("nan")] * n
    fvg_bot  = [float("nan")] * n

    pip = 0.0001

    for i in range(2, n):
        curr_low  = df["Low"].iloc[i]
        curr_high = df["High"].iloc[i]
        prev_low  = df["Low"].iloc[i - 2]
        prev_high = df["High"].iloc[i - 2]

        # Bullish FVG: current low above prior bar's high (imbalance to upside)
        if curr_low > prev_high:
            gap_pips = (curr_low - prev_high) / pip
            if gap_pips >= min_gap_pips:
                fvg_type[i] = "bullish"
                fvg_bot[i]  = prev_high
                fvg_top[i]  = curr_low

        # Bearish FVG: current high below prior bar's low (imbalance to downside)
        elif curr_high < prev_low:
            gap_pips = (prev_low - curr_high) / pip
            if gap_pips >= min_gap_pips:
                fvg_type[i] = "bearish"
                fvg_bot[i]  = curr_high
                fvg_top[i]  = prev_low

    df["fvg_type"] = fvg_type
    df["fvg_top"]  = fvg_top
    df["fvg_bot"]  = fvg_bot
    return df
