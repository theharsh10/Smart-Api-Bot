"""
Phase 7 — Session VWAP.

Resets at the start of each trading day (IST calendar date), since
VWAP is meaningless carried over from a prior session.
"""

from __future__ import annotations

import pandas as pd


def session_vwap(df: pd.DataFrame) -> pd.Series:
    """
    df must have a tz-aware IST DatetimeIndex and columns: high, low, close, volume.
    Returns cumulative typical-price VWAP, resetting at each new calendar date.
    """
    typical_price = (df["high"] + df["low"] + df["close"]) / 3
    tp_vol = typical_price * df["volume"]

    session_key = df.index.tz_convert("Asia/Kolkata").date
    cum_tp_vol = tp_vol.groupby(session_key).cumsum()
    cum_vol = df["volume"].groupby(session_key).cumsum()

    return cum_tp_vol / cum_vol.replace(0, pd.NA)
