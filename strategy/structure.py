"""
SMC Structure Detection — swing highs/lows, BoS, CHoCH.
"""
import pandas as pd
import numpy as np


def compute_swing_hl(df: pd.DataFrame, lookback: int = 20) -> pd.DataFrame:
    """
    Identifies swing highs and swing lows.
    Swing high: higher than all bars lookback bars to the left AND right.
    Swing low:  lower  than all bars lookback bars to the left AND right.

    Adds columns:
        swing_high (bool)
        swing_low  (bool)
        local_top    (price at swing high, NaN otherwise)
        local_bottom (price at swing low,  NaN otherwise)
    """
    df = df.copy()
    high = df["High"]
    low  = df["Low"]
    n    = len(df)

    swing_high = [False] * n
    swing_low  = [False] * n

    for i in range(lookback, n - lookback):
        left_high  = high.iloc[i - lookback : i].values
        right_high = high.iloc[i + 1 : i + lookback + 1].values
        left_low   = low.iloc[i - lookback : i].values
        right_low  = low.iloc[i + 1 : i + lookback + 1].values

        if high.iloc[i] > left_high.max() and high.iloc[i] > right_high.max():
            swing_high[i] = True
        if low.iloc[i] < left_low.min() and low.iloc[i] < right_low.min():
            swing_low[i] = True

    df["swing_high"]  = swing_high
    df["swing_low"]   = swing_low
    df["local_top"]   = df["High"].where(df["swing_high"])
    df["local_bottom"] = df["Low"].where(df["swing_low"])

    return df


def detect_bos_choch(df: pd.DataFrame, lookback: int = 20) -> pd.DataFrame:
    """
    Break of Structure (BoS): price closes above prior swing high (bullish)
    or below prior swing low (bearish).

    Change of Character (CHoCH): structure shift — a swing low/high that breaks
    the prior wave structure, signalling potential trend change.

    Adds columns:
        bos   : None | "bullish" | "bearish"
        choch : None | "bullish" | "bearish"
    """
    df = df.copy()
    n = len(df)

    if n < lookback + 2:
        df["bos"]   = None
        df["choch"] = None
        return df

    highs  = df["High"].values
    lows   = df["Low"].values
    closes = df["Close"].values

    bos_vals   = [None] * n
    choch_vals = [None] * n

    # Track ordered swing points
    swing_highs = []   # list of (idx, price)
    swing_lows  = []   # list of (idx, price)

    for i in range(lookback, n - lookback):
        if df["swing_high"].iloc[i]:
            swing_highs.append((i, highs[i]))
        if df["swing_low"].iloc[i]:
            swing_lows.append((i, lows[i]))

        # Need at least 2 of each to detect structure
        if len(swing_highs) < 2 or len(swing_lows) < 2:
            continue

        # Most recent two swing highs and lows
        sh1_idx, sh1_val = swing_highs[-2]
        sh2_idx, sh2_val = swing_highs[-1]   # most recent
        sl1_idx, sl1_val = swing_lows[-2]
        sl2_idx, sl2_val = swing_lows[-1]    # most recent

        # ── Bullish BoS: close above most recent swing high ─────────────
        if sh2_idx < i and closes[i] > sh2_val:
            # Make sure this swing high is part of the current structure
            bos_vals[i] = "bullish"

        # ── Bearish BoS: close below most recent swing low ────────────
        if sl2_idx < i and closes[i] < sl2_val:
            bos_vals[i] = "bearish"

        # ── Bullish CHoCH: most recent swing low breaks below prior swing low
        #    AND price is currently above most recent swing high (trend shift)
        if sl2_idx > sl1_idx and sl2_val < sl1_val:
            if closes[i] > sh2_val:
                choch_vals[i] = "bullish"

        # ── Bearish CHoCH: most recent swing high breaks above prior swing high
        #    AND price is currently below most recent swing low
        if sh2_idx > sh1_idx and sh2_val > sh1_val:
            if closes[i] < sl2_val:
                choch_vals[i] = "bearish"

    df["bos"]   = bos_vals
    df["choch"] = choch_vals
    return df
