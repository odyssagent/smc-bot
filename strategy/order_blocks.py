"""
Order Block (OB) detection.
Bullish OB = 1-3 consecutive bearish candles followed by a strong bullish candle
             (body ≥ threshold_pct of total range).
Bearish OB = 1-3 consecutive bullish candles followed by a strong bearish candle.
The OB zone is the high-low range of the qualifying candles.
"""
import pandas as pd


def detect_order_blocks(
    df: pd.DataFrame,
    max_bars: int = 3,
    threshold_pct: float = 0.6,
) -> pd.DataFrame:
    """
    Adds columns:
        ob_type : None | "bullish" | "bearish"
        ob_top  : float
        ob_bot  : float
    """
    df = df.copy()
    n = len(df)
    ob_type = [None] * n
    ob_top  = [float("nan")] * n
    ob_bot  = [float("nan")] * n

    for i in range(max_bars, n):
        curr_range = df["High"].iloc[i] - df["Low"].iloc[i]
        if curr_range == 0:
            continue

        curr_body = abs(df["Close"].iloc[i] - df["Open"].iloc[i])
        body_ratio = curr_body / curr_range
        if body_ratio < threshold_pct:
            continue

        is_bullish_bar = df["Close"].iloc[i] > df["Open"].iloc[i]

        # Scan back up to max_bars for a run of opposite candles
        for back in range(1, max_bars + 1):
            idx = i - back
            if idx < 0:
                break

            prev_range = df["High"].iloc[idx] - df["Low"].iloc[idx]
            if prev_range == 0:
                break

            prev_body = abs(df["Close"].iloc[idx] - df["Open"].iloc[idx])
            prev_bullish = df["Close"].iloc[idx] > df["Open"].iloc[idx]

            # Each bar in the run must be opposite to the triggering bar
            run_ok = prev_bullish != is_bullish_bar
            if not run_ok:
                break

            # The run bar must also have a meaningful body
            if prev_body / prev_range < threshold_pct:
                break

            # Valid OB — build zone from the run
            zone_high = df["High"].iloc[i - back : i + 1].max()
            zone_low  = df["Low"].iloc[i - back : i + 1].min()

            if is_bullish_bar:
                ob_type[i] = "bullish"
                ob_bot[i]  = zone_low
                ob_top[i]  = zone_high
            else:
                ob_type[i] = "bearish"
                ob_bot[i]  = zone_low
                ob_top[i]  = zone_high
            break

    df["ob_type"] = ob_type
    df["ob_top"]  = ob_top
    df["ob_bot"]  = ob_bot
    return df
