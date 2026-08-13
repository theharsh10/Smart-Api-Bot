from datetime import datetime
from unittest.mock import MagicMock

import pytest

from data.historical_data import HistoricalDataClient, HistoricalDataError


def _session_with(resp):
    session = MagicMock()
    session.client.getCandleData.return_value = resp
    return session


def test_fetch_candles_success():
    resp = {
        "status": True,
        "data": [
            ["2024-11-20T09:15:00+05:30", "100", "105", "99", "104", "1000"],
            ["2024-11-20T09:16:00+05:30", "104", "106", "103", "105", "1200"],
            # duplicate timestamp should be dropped
            ["2024-11-20T09:16:00+05:30", "104", "106", "103", "105", "1200"],
        ],
    }
    client = HistoricalDataClient(session=_session_with(resp))
    df = client.fetch_candles(
        exchange="NSE",
        symbol_token="26000",
        timeframe="1m",
        from_date=datetime(2024, 11, 20, 9, 15),
        to_date=datetime(2024, 11, 20, 9, 20),
    )
    assert len(df) == 2
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert df.index.is_monotonic_increasing


def test_fetch_candles_empty_returns_empty_df():
    resp = {"status": True, "data": []}
    client = HistoricalDataClient(session=_session_with(resp))
    df = client.fetch_candles(
        exchange="NSE", symbol_token="26000", timeframe="5m",
        from_date=datetime(2024, 11, 20, 9, 15),
        to_date=datetime(2024, 11, 20, 9, 20),
    )
    assert df.empty


def test_fetch_candles_rejected_raises():
    resp = {"status": False, "message": "invalid token"}
    client = HistoricalDataClient(session=_session_with(resp))
    with pytest.raises(HistoricalDataError, match="invalid token"):
        client.fetch_candles(
            exchange="NSE", symbol_token="bad", timeframe="1m",
            from_date=datetime(2024, 11, 20, 9, 15),
            to_date=datetime(2024, 11, 20, 9, 20),
        )


def test_invalid_timeframe_raises():
    client = HistoricalDataClient(session=_session_with({"status": True, "data": []}))
    with pytest.raises(ValueError):
        client.fetch_candles(
            exchange="NSE", symbol_token="26000", timeframe="3m",
            from_date=datetime(2024, 11, 20, 9, 15),
            to_date=datetime(2024, 11, 20, 9, 20),
        )
