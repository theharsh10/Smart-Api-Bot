"""
Phase 7 — ATR (Average True Range).

Implemented directly on pandas rather than pulled from a TA library so
the exact smoothing method (Wilder's) is explicit and testable, and so
Supertrend/ADX (which both depend on ATR) share one implementation.
"""

from __future__ import annotations

import pandas as pd


def true_range(df: pd.DataFrame) -> pd.Series:
    """df must have columns: high, low, close (close is the PREVIOUS bar's close for TR)."""
    prev_close = df["close"].shift(1)
    tr1 = df["high"] - df["low"]
    tr2 = (df["high"] - prev_close).abs()
    tr3 = (df["low"] - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Wilder's smoothed ATR. First `period` values are NaN (insufficient
    warm-up data) rather than being backfilled with lookahead-biased
    approximations — callers must not trade on NaN indicator values.
    """
    tr = true_range(df)
    return tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
