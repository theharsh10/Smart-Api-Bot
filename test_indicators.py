import numpy as np
import pandas as pd
import pytest

from indicators.volatility import atr, true_range
from indicators.momentum import rsi
from indicators.trend import ema, adx, supertrend, triple_supertrend, SupertrendParams
from indicators.volume import volume_ma, volume_ratio
from indicators.vwap import session_vwap
from utils.time_utils import IST


def make_trending_df(n=60, start=100.0, step=1.0, seed=0):
    """Simple monotonically-rising synthetic OHLCV for trend-indicator sanity checks."""
    rng = np.random.default_rng(seed)
    closes = start + np.cumsum(np.full(n, step)) + rng.normal(0, 0.1, n)
    highs = closes + rng.uniform(0.1, 0.5, n)
    lows = closes - rng.uniform(0.1, 0.5, n)
    opens = closes - step / 2
    volume = rng.uniform(1000, 2000, n)
    idx = pd.date_range("2024-11-20 09:15", periods=n, freq="1min", tz=IST)
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes, "volume": volume},
        index=idx,
    )


def make_choppy_df(n=60, seed=1):
    """Oscillating synthetic data for sideways/low-ADX checks."""
    rng = np.random.default_rng(seed)
    closes = 100 + np.sin(np.linspace(0, 20, n)) * 2 + rng.normal(0, 0.05, n)
    highs = closes + 0.3
    lows = closes - 0.3
    opens = closes
    volume = rng.uniform(500, 600, n)
    idx = pd.date_range("2024-11-20 09:15", periods=n, freq="1min", tz=IST)
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes, "volume": volume},
        index=idx,
    )


# ---------------------------------------------------------------- ATR

def test_atr_warm_up_is_nan_then_positive():
    df = make_trending_df()
    result = atr(df, period=14)
    assert result.iloc[:13].isna().all()
    assert result.iloc[20:].gt(0).all()


# ---------------------------------------------------------------- RSI

def test_rsi_high_in_strong_uptrend():
    df = make_trending_df(step=1.0)
    result = rsi(df["close"], period=14)
    assert result.iloc[-1] > 60


def test_rsi_bounds_0_to_100():
    df = make_choppy_df()
    result = rsi(df["close"], period=14).dropna()
    assert (result >= 0).all() and (result <= 100).all()


# ---------------------------------------------------------------- EMA

def test_ema_tracks_trend_direction():
    df = make_trending_df(step=1.0)
    fast = ema(df["close"], 9)
    slow = ema(df["close"], 21)
    # In a sustained uptrend, fast EMA should end up above slow EMA
    assert fast.iloc[-1] > slow.iloc[-1]


# ---------------------------------------------------------------- ADX

def test_adx_higher_in_trend_than_chop():
    trend_df = make_trending_df(step=1.0)
    chop_df = make_choppy_df()

    trend_adx = adx(trend_df, period=14)["adx"].iloc[-1]
    chop_adx = adx(chop_df, period=14)["adx"].iloc[-1]

    assert trend_adx > chop_adx


# ---------------------------------------------------------------- Supertrend

def test_supertrend_bullish_in_uptrend():
    df = make_trending_df(step=1.5)
    st = supertrend(df, period=10, multiplier=3.0)
    assert st["trend"].iloc[-1] == 1


def test_supertrend_no_lookahead_prefix_stable():
    """
    The trend value at bar i must not change when future bars are
    appended — i.e. no peeking forward. We check this by computing
    Supertrend on a truncated series and comparing overlapping history.
    """
    df = make_trending_df(n=60, step=1.0)
    full = supertrend(df, period=10, multiplier=3.0)
    truncated = supertrend(df.iloc[:40], period=10, multiplier=3.0)

    common_idx = truncated.index
    pd.testing.assert_series_equal(
        full.loc[common_idx, "trend"], truncated["trend"], check_names=False
    )


def test_triple_supertrend_counts():
    df = make_trending_df(step=1.5)
    params = [
        SupertrendParams(period=7, multiplier=3),
        SupertrendParams(period=10, multiplier=3),
        SupertrendParams(period=12, multiplier=4),
    ]
    result = triple_supertrend(df, params)
    last = result.iloc[-1]
    assert last["bull_count"] + last["bear_count"] == 3
    assert last["bull_count"] >= 2  # strong uptrend should show majority bullish


# ---------------------------------------------------------------- Volume

def test_volume_ratio_above_one_on_spike():
    idx = pd.date_range("2024-11-20 09:15", periods=25, freq="1min", tz=IST)
    vol = pd.Series([1000.0] * 24 + [5000.0], index=idx)
    ratio = volume_ratio(vol, period=20)
    assert ratio.iloc[-1] > 2.0


# ---------------------------------------------------------------- VWAP

def test_vwap_resets_each_session():
    idx = pd.date_range("2024-11-20 09:15", periods=3, freq="1min", tz=IST).append(
        pd.date_range("2024-11-21 09:15", periods=3, freq="1min", tz=IST)
    )
    df = pd.DataFrame(
        {
            "high": [101, 102, 103, 201, 202, 203],
            "low": [99, 100, 101, 199, 200, 201],
            "close": [100, 101, 102, 200, 201, 202],
            "volume": [10, 10, 10, 10, 10, 10],
        },
        index=idx,
    )
    result = session_vwap(df)
    # Day 2's first VWAP value should equal day 2's first typical price,
    # not be dragged down by day 1's much lower prices.
    day2_first_typical = (201 + 199 + 200) / 3
    assert abs(result.iloc[3] - day2_first_typical) < 0.01


def test_vwap_between_high_and_low_of_session():
    df = make_trending_df(n=30)
    result = session_vwap(df).dropna()
    assert (result >= df["low"].cummin()).all()
    assert (result <= df["high"].cummax()).all()
