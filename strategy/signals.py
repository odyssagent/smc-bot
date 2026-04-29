"""
SMC Signal Detection.
Combines structure (BoS/CHoCH), FVG, order blocks, and liquidity
into a unified LONG or SHORT entry signal.

Signal logic per bar:
  LONG:
    1. Bullish BoS or bullish CHoCH (structure confirmed)
    2. Price has retraced INTO a bullish FVG or bullish OB zone
    3. No BSL has just run (liquidity sweep ahead of entry)
  SHORT:
    1. Bearish BoS or bearish CHoCH
    2. Price has retraced INTO a bearish FVG or bearish OB zone
    3. No SSL has just run

Entry/stop/target derived from ATR. RR must meet min_rr threshold.
conf_level = number of aligned SMC factors (structure + zone + no liquidity = 3).
"""
import pandas as pd
from typing import Literal

SignalType = Literal["SMC_LONG", "SMC_SHORT", "NONE"]


def detect_smc_signal(
    df: pd.DataFrame,
    atr_period: int = 14,
    min_rr: float = 3.0,
    atr_stop_mult: float = 0.5,
    atr_target_mult: float = 1.5,
) -> pd.DataFrame:
    """
    Enriches df with SMC signal columns:
        signal_type   : SignalType
        entry_price   : float
        stop_price    : float
        target_price  : float
        rr            : float
        conf_level    : int (1–3)
    """
    df = df.copy()
    n = len(df)

    signal_type   = [None] * n
    entry_price  = [float("nan")] * n
    stop_price   = [float("nan")] * n
    target_price = [float("nan")] * n
    rr_list      = [float("nan")] * n
    conf_level   = [0] * n

    atr = _compute_atr(df, atr_period)

    for i in range(20, n):   # need lookback bars for structure
        # ── LONG entry ───────────────────────────────────────────────────────
        struct_long = df["bos"].iloc[i] == "bullish" or df["choch"].iloc[i] == "bullish"

        if struct_long:
            conf = 1

            # Zone detection: FVG or OB
            fvg_long = df["fvg_type"].iloc[i] == "bullish"
            ob_long  = df["ob_type"].iloc[i]  == "bullish"
            has_zone = fvg_long or ob_long

            if has_zone:
                conf += 1
                zone_bot = df["fvg_bot"].iloc[i] if fvg_long else df["ob_bot"].iloc[i]
                zone_top = df["fvg_top"].iloc[i] if fvg_long else df["ob_top"].iloc[i]
                entry = zone_bot * 1.0001   # just inside the zone bottom

            # Liquidity filter: no recent BSL
            no_bsl = df["liq_type"].iloc[i] != "BSL"
            if no_bsl:
                conf += 1

            if conf >= 2 and has_zone:
                atr_val = float(atr.iloc[i]) if not pd.isna(atr.iloc[i]) else 0
                stop    = entry - atr_val * atr_stop_mult
                target  = entry + atr_val * atr_target_mult
                risk    = entry - stop
                rr      = (target - entry) / risk if risk > 0 else 0

                if rr >= min_rr:
                    signal_type[i]   = "SMC_LONG"
                    entry_price[i]   = round(entry, 6)
                    stop_price[i]    = round(stop, 6)
                    target_price[i]  = round(target, 6)
                    rr_list[i]       = round(rr, 2)
                    conf_level[i]    = conf

        # ── SHORT entry ─────────────────────────────────────────────────────
        struct_short = df["bos"].iloc[i] == "bearish" or df["choch"].iloc[i] == "bearish"

        if struct_short:
            conf = 1

            fvg_short = df["fvg_type"].iloc[i] == "bearish"
            ob_short  = df["ob_type"].iloc[i]  == "bearish"
            has_zone  = fvg_short or ob_short

            if has_zone:
                conf += 1
                zone_top = df["fvg_top"].iloc[i] if fvg_short else df["ob_top"].iloc[i]
                zone_bot = df["fvg_bot"].iloc[i] if fvg_short else df["ob_bot"].iloc[i]
                entry    = zone_top * 0.9999    # just inside the zone top

            no_ssl = df["liq_type"].iloc[i] != "SSL"
            if no_ssl:
                conf += 1

            if conf >= 2 and has_zone:
                atr_val = float(atr.iloc[i]) if not pd.isna(atr.iloc[i]) else 0
                stop    = entry + atr_val * atr_stop_mult
                target  = entry - atr_val * atr_target_mult
                risk    = stop - entry
                rr      = (entry - target) / risk if risk > 0 else 0

                if rr >= min_rr:
                    signal_type[i]   = "SMC_SHORT"
                    entry_price[i]   = round(entry, 6)
                    stop_price[i]    = round(stop, 6)
                    target_price[i]  = round(target, 6)
                    rr_list[i]       = round(rr, 2)
                    conf_level[i]    = conf

    df["signal_type"]   = signal_type
    df["entry_price"]   = entry_price
    df["stop_price"]    = stop_price
    df["target_price"]  = target_price
    df["rr"]            = rr_list
    df["conf_level"]    = conf_level
    return df


def _compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high  = df["High"]
    low   = df["Low"]
    close = df["Close"]
    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low  - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()
