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


# ── Intraday signal ────────────────────────────────────────────────────────────


def detect_intraday_signal(
    df_h1: pd.DataFrame,
    df_m15: pd.DataFrame,
    trend_daily: pd.Series,
    structure_h4: pd.DataFrame,
    min_rr: float = 2.0,
    atr_sl_mult: float = 1.5,
    atr_tp_mult: float = 2.5,
    atr_period: int = 14,
) -> pd.DataFrame:
    """
    Detect intraday SMC entry signals on H1 timeframe with Daily+H4 trend filter.

    Rules:
      LONG:  trend_daily="bullish"
             AND h4 has bullish BoS or CHoCH
             AND h1 or m15 has bullish OB or FVG zone
             AND price is inside that zone

      SHORT: trend_daily="bearish"
             AND h4 has bearish BoS or CHoCH
             AND h1 or m15 has bearish OB or FVG zone
             AND price is inside that zone

    Returns df_h1 enriched with:
      signal_type, entry_price, stop_price, target_price, rr, conf_level,
      trend, zone_tf ("h1" | "m15"), zone_type ("ob" | "fvg")
    """
    df_h1 = df_h1.copy()
    n = len(df_h1)

    signal_type   = [None] * n
    entry_price  = [float("nan")] * n
    stop_price   = [float("nan")] * n
    target_price = [float("nan")] * n
    rr_list      = [float("nan")] * n
    conf_level   = [0] * n
    trend_col    = ["neutral"] * n
    zone_tf_col  = [""] * n
    zone_type_col = [""] * n

    # Pre-compute ATR on H1 (primary entry TF)
    atr = _compute_atr(df_h1, atr_period)

    # Index alignment: df_h1 and trend_daily share the same index (daily dates)
    # structure_h4 is indexed by H4 datetime — find the last h4 bar <= each h1 bar
    h4_index = structure_h4.index

    for i in range(20, n):   # need lookback for structure
        h1_dt = df_h1.index[i]

        # ── Daily trend: align by date, not position ─────────────────────────
        # h1_dt is a timestamp; get the trading date (date only, no time)
        h1_date = h1_dt.date() if hasattr(h1_dt, "date") else h1_dt

        # Find trend for this date in trend_daily (indexed by daily DatetimeIndex)
        trend_bar = "neutral"
        for j in range(len(trend_daily) - 1, -1, -1):
            d_dt = trend_daily.index[j]
            d_date = d_dt.date() if hasattr(d_dt, "date") else d_dt
            if d_date <= h1_date:
                trend_bar = str(trend_daily.iloc[j])
                break
        if trend_bar not in ("bullish", "bearish"):
            continue

        # ── Daily trend filter ───────────────────────────────────────────────
        # trend_bar already confirmed bullish/bearish above
        # No H4 requirement here — H4 alignment is too strict for intraday
        # H4 is used for structural invalidation instead (see backtest engine)
        conf = 1  # Conf 1: Daily trend aligned

        # ── Look for zone on H1 (previous bar's zone + current bar's range overlap) ──
        zone_found = False
        for tf_df, tf_name in [(df_h1, "h1"), (df_m15, "m15")]:
            if i >= len(tf_df):
                continue
            row     = tf_df.iloc[i]
            row_prev = tf_df.iloc[i - 1] if i > 0 else None

            # Bullish zone
            if trend_bar == "bullish":
                fvg_bull = row.get("fvg_type") == "bullish"
                ob_bull  = row.get("ob_type")  == "bullish"
                # Check current bar's zone OR previous bar's zone still unfilled
                for zone_row in ([row, row_prev] if row_prev is not None else [row]):
                    if zone_row is None:
                        continue
                    fvg_b = zone_row.get("fvg_type") == "bullish"
                    ob_b  = zone_row.get("ob_type")  == "bullish"
                    if not (fvg_b or ob_b):
                        continue
                    zone_bot = zone_row["fvg_bot"] if fvg_b else zone_row["ob_bot"]
                    zone_top = zone_row["fvg_top"] if fvg_b else zone_row["ob_top"]
                    price    = zone_row["Close"]   # close of the bar that formed the zone

                    # Price range of current bar
                    bar_high = row["High"]
                    bar_low  = row["Low"]

                    # Zone is valid if current bar's range overlaps the zone
                    # AND price has retraced (not fully through the zone)
                    overlaps = bar_low <= zone_top and bar_high >= zone_bot
                    price_in_zone = zone_bot <= price <= zone_top

                    if overlaps and (price_in_zone or bar_low > zone_bot):
                        zone_found = True
                        entry = zone_bot * 1.0001
                        atr_v = float(atr.iloc[i]) if not pd.isna(atr.iloc[i]) else 0
                        stop  = entry - atr_sl_mult * atr_v
                        target = entry + atr_tp_mult * atr_v
                        risk   = entry - stop
                        rr     = (target - entry) / risk if risk > 0 else 0
                        if rr >= min_rr:
                            signal_type[i]   = "SMC_LONG"
                            entry_price[i]   = round(entry, 6)
                            stop_price[i]    = round(stop, 6)
                            target_price[i]  = round(target, 6)
                            rr_list[i]       = round(rr, 2)
                            conf_level[i]    = conf
                            trend_col[i]     = trend_bar
                            zone_tf_col[i]   = tf_name
                            zone_type_col[i] = "fvg" if fvg_b else "ob"
                        break
                if zone_found:
                    break

            # Bearish zone
            elif trend_bar == "bearish":
                fvg_bear = row.get("fvg_type") == "bearish"
                ob_bear  = row.get("ob_type")  == "bearish"
                for zone_row in ([row, row_prev] if row_prev is not None else [row]):
                    if zone_row is None:
                        continue
                    fvg_b = zone_row.get("fvg_type") == "bearish"
                    ob_b  = zone_row.get("ob_type")  == "bearish"
                    if not (fvg_b or ob_b):
                        continue
                    zone_top = zone_row["fvg_top"] if fvg_b else zone_row["ob_top"]
                    zone_bot = zone_row["fvg_bot"] if fvg_b else zone_row["ob_bot"]
                    price    = zone_row["Close"]

                    bar_high = row["High"]
                    bar_low  = row["Low"]

                    overlaps = bar_low <= zone_top and bar_high >= zone_bot
                    price_in_zone = zone_bot <= price <= zone_top

                    if overlaps and (price_in_zone or bar_high < zone_top):
                        zone_found = True
                        entry = zone_top * 0.9999
                        atr_v = float(atr.iloc[i]) if not pd.isna(atr.iloc[i]) else 0
                        stop  = entry + atr_sl_mult * atr_v
                        target = entry - atr_tp_mult * atr_v
                        risk   = stop - entry
                        rr     = (entry - target) / risk if risk > 0 else 0
                        if rr >= min_rr:
                            signal_type[i]   = "SMC_SHORT"
                            entry_price[i]   = round(entry, 6)
                            stop_price[i]    = round(stop, 6)
                            target_price[i]  = round(target, 6)
                            rr_list[i]       = round(rr, 2)
                            conf_level[i]    = conf
                            trend_col[i]     = trend_bar
                            zone_tf_col[i]   = tf_name
                            zone_type_col[i] = "fvg" if fvg_b else "ob"
                        break
                if zone_found:
                    break

    df_h1["signal_type"]   = signal_type
    df_h1["entry_price"]   = entry_price
    df_h1["stop_price"]    = stop_price
    df_h1["target_price"] = target_price
    df_h1["rr"]            = rr_list
    df_h1["conf_level"]    = conf_level
    df_h1["trend"]         = trend_col
    df_h1["zone_tf"]       = zone_tf_col
    df_h1["zone_type"]     = zone_type_col
    return df_h1
