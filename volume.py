"""
Phase 7 — Volume indicators.
"""

from __future__ import annotations

import pandas as pd


def volume_ma(volume: pd.Series, period: int = 20) -> pd.Series:
    return volume.rolling(window=period, min_periods=period).mean()


def volume_ratio(volume: pd.Series, period: int = 20) -> pd.Series:
    """Current volume / rolling average volume. >1 means expansion."""
    ma = volume_ma(volume, period)
    return volume / ma
