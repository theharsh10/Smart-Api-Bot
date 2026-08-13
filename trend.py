"""
Phase 7 — Trend indicators: EMA, ADX/+DI/-DI, Supertrend.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from indicators.volatility import atr, true_range


def ema(close: pd.Series, period: int) -> pd.Series:
    return close.ewm(span=period, adjust=False, min_periods=period).mean()


def adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """
    Returns a DataFrame with columns: plus_di, minus_di, adx.
    df must have columns: high, low, close.
    """
    high, low = df["high"], df["low"]

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=df.index
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=df.index
    )

    tr = true_range(df)
    smoothed_tr = tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    smoothed_plus_dm = plus_dm.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    smoothed_minus_dm = minus_dm.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()

    plus_di = 100 * (smoothed_plus_dm / smoothed_tr)
    minus_di = 100 * (smoothed_minus_dm / smoothed_tr)

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    adx_val = dx.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()

    return pd.DataFrame({"plus_di": plus_di, "minus_di": minus_di, "adx": adx_val})


@dataclass(frozen=True)
class SupertrendParams:
    period: int
    multiplier: float


def supertrend(df: pd.DataFrame, period: int = 10, multiplier: float = 3.0) -> pd.DataFrame:
    """
    Returns a DataFrame with columns: supertrend (the line value) and
    trend (+1 for bullish / -1 for bearish), computed causally — each
    row only uses data up to and including that row.
    """
    atr_series = atr(df, period)
    hl2 = (df["high"] + df["low"]) / 2

    upper_band = hl2 + multiplier * atr_series
    lower_band = hl2 - multiplier * atr_series

    final_upper = upper_band.copy()
    final_lower = lower_band.copy()
    trend = pd.Series(index=df.index, dtype="int64")
    st_line = pd.Series(index=df.index, dtype="float64")

    close = df["close"]

    for i in range(len(df)):
        if i == 0 or pd.isna(atr_series.iloc[i]):
            trend.iloc[i] = 1
            st_line.iloc[i] = final_lower.iloc[i] if not pd.isna(final_lower.iloc[i]) else np.nan
            continue

        # Band "sticking" logic — bands only move in the trend's favor
        if close.iloc[i - 1] > final_upper.iloc[i - 1]:
            pass  # final_upper already computed fresh this bar
        if upper_band.iloc[i] < final_upper.iloc[i - 1] or close.iloc[i - 1] > final_upper.iloc[i - 1]:
            final_upper.iloc[i] = upper_band.iloc[i]
        else:
            final_upper.iloc[i] = final_upper.iloc[i - 1]

        if lower_band.iloc[i] > final_lower.iloc[i - 1] or close.iloc[i - 1] < final_lower.iloc[i - 1]:
            final_lower.iloc[i] = lower_band.iloc[i]
        else:
            final_lower.iloc[i] = final_lower.iloc[i - 1]

        prev_trend = trend.iloc[i - 1]
        if prev_trend == 1:
            trend.iloc[i] = -1 if close.iloc[i] < final_lower.iloc[i] else 1
        else:
            trend.iloc[i] = 1 if close.iloc[i] > final_upper.iloc[i] else -1

        st_line.iloc[i] = final_lower.iloc[i] if trend.iloc[i] == 1 else final_upper.iloc[i]

    # Blank out rows during ATR warm-up — no signal should be trusted there
    warm_up_mask = atr_series.isna()
    trend = trend.mask(warm_up_mask)
    st_line = st_line.mask(warm_up_mask)

    return pd.DataFrame({"supertrend": st_line, "trend": trend})


def triple_supertrend(df: pd.DataFrame, params: list[SupertrendParams]) -> pd.DataFrame:
    """
    Runs multiple Supertrends and returns a summary DataFrame with one
    trend column per config plus bull_count/bear_count (spec section 9).
    """
    result = pd.DataFrame(index=df.index)
    trend_cols = []
    for i, p in enumerate(params, start=1):
        st = supertrend(df, period=p.period, multiplier=p.multiplier)
        col = f"st{i}_trend"
        result[col] = st["trend"]
        trend_cols.append(col)

    result["bull_count"] = (result[trend_cols] == 1).sum(axis=1)
    result["bear_count"] = (result[trend_cols] == -1).sum(axis=1)
    # NaN if any component is still warming up, so partial counts aren't trusted
    any_nan = result[trend_cols].isna().any(axis=1)
    result.loc[any_nan, ["bull_count", "bear_count"]] = np.nan
    return result
