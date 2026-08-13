from datetime import datetime

import pytest

from data.candle_builder import CandleBuilder, CandleStatus, DuplicateOrStaleTickError
from utils.time_utils import IST


def ist(y, m, d, h, mi, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=IST)


def test_single_timeframe_basic_ohlcv():
    builder = CandleBuilder(symbol="NIFTY", timeframes=["1m"])

    builder.on_tick(ist(2024, 11, 20, 9, 15, 0), 100.0, 10)
    builder.on_tick(ist(2024, 11, 20, 9, 15, 20), 105.0, 5)
    builder.on_tick(ist(2024, 11, 20, 9, 15, 40), 98.0, 5)

    open_candle = builder.get_open_candle("1m")
    assert open_candle.open == 100.0
    assert open_candle.high == 105.0
    assert open_candle.low == 98.0
    assert open_candle.close == 98.0
    assert open_candle.volume == 20
    assert open_candle.status == CandleStatus.OPEN


def test_candle_closes_on_next_bucket():
    builder = CandleBuilder(symbol="NIFTY", timeframes=["1m"])

    builder.on_tick(ist(2024, 11, 20, 9, 15, 0), 100.0, 10)
    builder.on_tick(ist(2024, 11, 20, 9, 15, 59), 102.0, 10)
    closed = builder.on_tick(ist(2024, 11, 20, 9, 16, 0), 103.0, 5)

    assert len(closed) == 1
    assert closed[0].status == CandleStatus.CLOSED
    assert closed[0].close == 102.0
    assert builder.get_open_candle("1m").open == 103.0


def test_multi_timeframe_boundaries_align_independently():
    builder = CandleBuilder(symbol="NIFTY", timeframes=["1m", "5m", "15m"])

    # Tick within first minute of the day
    builder.on_tick(ist(2024, 11, 20, 9, 15, 0), 100.0, 1)
    # Advance to 9:16 -> 1m closes, 5m and 15m stay open (same bucket)
    closed = builder.on_tick(ist(2024, 11, 20, 9, 16, 0), 101.0, 1)
    tf_closed = {c.timeframe for c in closed}
    assert tf_closed == {"1m"}

    # Advance to 9:20 -> 1m closes again, 5m closes (9:15-9:20 bucket), 15m stays open
    closed = builder.on_tick(ist(2024, 11, 20, 9, 20, 0), 102.0, 1)
    tf_closed = {c.timeframe for c in closed}
    assert tf_closed == {"1m", "5m"}

    # Advance to 9:30 -> 1m, 5m, and 15m (9:15-9:30) all close
    closed = builder.on_tick(ist(2024, 11, 20, 9, 30, 0), 103.0, 1)
    tf_closed = {c.timeframe for c in closed}
    assert tf_closed == {"1m", "5m", "15m"}


def test_stale_tick_raises():
    builder = CandleBuilder(symbol="NIFTY", timeframes=["1m"])
    builder.on_tick(ist(2024, 11, 20, 9, 20, 0), 100.0, 1)
    with pytest.raises(DuplicateOrStaleTickError):
        builder.on_tick(ist(2024, 11, 20, 9, 15, 0), 99.0, 1)


def test_naive_timestamp_rejected():
    builder = CandleBuilder(symbol="NIFTY", timeframes=["1m"])
    with pytest.raises(ValueError):
        builder.on_tick(datetime(2024, 11, 20, 9, 15, 0), 100.0, 1)


def test_no_missing_candle_silently_skipped_across_gap():
    """
    If ticks jump from 9:15 straight to 9:20 (a gap with no ticks in
    between), we should NOT fabricate 9:16-9:19 candles — but we must
    correctly close the 9:15 candle and open exactly one new candle at
    9:20, not silently merge/skip.
    """
    builder = CandleBuilder(symbol="NIFTY", timeframes=["1m"])
    builder.on_tick(ist(2024, 11, 20, 9, 15, 0), 100.0, 1)
    closed = builder.on_tick(ist(2024, 11, 20, 9, 20, 0), 200.0, 1)

    assert len(closed) == 1
    assert closed[0].timestamp == ist(2024, 11, 20, 9, 15, 0)
    open_candle = builder.get_open_candle("1m")
    assert open_candle.timestamp == ist(2024, 11, 20, 9, 20, 0)
    assert open_candle.open == 200.0
