"""
Phase 6 — Candle builder.

Builds 1m/5m/15m OHLCV candles from a live tick stream. Each timeframe
gets its own independent bucket-aggregator so a 15m candle isn't
derived by resampling 1m candles (avoids compounding rounding/boundary
errors) — every timeframe aggregates directly from raw ticks.

Rules enforced (spec section 40):
- Correct candle boundaries aligned to timeframe (e.g. 09:15-09:16 for 1m)
- IST timezone throughout
- No duplicate candles (a tick for an already-closed bucket is rejected)
- A candle is explicitly OPEN until its bucket time elapses, then CLOSED
- Nothing here "signals" on an OPEN candle — that's the strategy layer's job
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

from utils.logger import get_logger
from utils.time_utils import IST

log = get_logger(__name__)

TIMEFRAME_MINUTES = {"1m": 1, "5m": 5, "15m": 15}


class CandleStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


@dataclass
class Candle:
    symbol: str
    timeframe: str
    timestamp: datetime  # bucket start time, IST, tz-aware
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    status: CandleStatus = CandleStatus.OPEN

    def update(self, price: float, volume: float) -> None:
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.close = price
        self.volume += volume


class DuplicateOrStaleTickError(Exception):
    """Raised when a tick arrives for a bucket that's already closed and gone."""


class CandleBuilder:
    """
    One instance handles one symbol across all configured timeframes.

    Usage:
        builder = CandleBuilder(symbol="NIFTY", timeframes=["1m", "5m", "15m"])
        for tick in stream:
            newly_closed = builder.on_tick(tick.timestamp, tick.price, tick.volume)
            for candle in newly_closed:
                ... persist / feed to indicators ...
    """

    def __init__(self, symbol: str, timeframes: list[str] | None = None):
        self.symbol = symbol
        self.timeframes = timeframes or list(TIMEFRAME_MINUTES.keys())
        for tf in self.timeframes:
            if tf not in TIMEFRAME_MINUTES:
                raise ValueError(f"Unsupported timeframe '{tf}'")

        self._current: dict[str, Candle | None] = {tf: None for tf in self.timeframes}
        self._last_bucket_start: dict[str, datetime | None] = {tf: None for tf in self.timeframes}
        self.closed_candles: dict[str, list[Candle]] = {tf: [] for tf in self.timeframes}

    def _bucket_start(self, timeframe: str, ts: datetime) -> datetime:
        minutes = TIMEFRAME_MINUTES[timeframe]
        ts = ts.astimezone(IST)
        floored_minute = (ts.minute // minutes) * minutes
        return ts.replace(minute=floored_minute, second=0, microsecond=0)

    def on_tick(self, timestamp: datetime, price: float, volume: float = 0.0) -> list[Candle]:
        """
        Feed one tick. Returns any candles that just closed as a result
        (usually 0 candles, occasionally 1+ across timeframes if this
        tick crosses multiple boundaries at once, e.g. the 15m mark).
        """
        if timestamp.tzinfo is None:
            raise ValueError("Tick timestamp must be timezone-aware (IST).")

        newly_closed: list[Candle] = []

        for tf in self.timeframes:
            bucket_start = self._bucket_start(tf, timestamp)
            last_bucket = self._last_bucket_start[tf]

            if last_bucket is not None and bucket_start < last_bucket:
                # A tick arrived for a bucket we've already moved past.
                raise DuplicateOrStaleTickError(
                    f"Stale tick for {tf}: bucket {bucket_start} is before "
                    f"current bucket {last_bucket}."
                )

            if last_bucket is None or bucket_start > last_bucket:
                # Close out the previous candle for this timeframe, if any.
                current = self._current[tf]
                if current is not None:
                    current.status = CandleStatus.CLOSED
                    self.closed_candles[tf].append(current)
                    newly_closed.append(current)

                # Open a fresh candle for the new bucket.
                self._current[tf] = Candle(
                    symbol=self.symbol,
                    timeframe=tf,
                    timestamp=bucket_start,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    volume=volume,
                    status=CandleStatus.OPEN,
                )
                self._last_bucket_start[tf] = bucket_start
            else:
                # Same bucket as before — update in place.
                self._current[tf].update(price, volume)

        return newly_closed

    def get_open_candle(self, timeframe: str) -> Candle | None:
        return self._current[timeframe]

    def get_closed_candles(self, timeframe: str) -> list[Candle]:
        return list(self.closed_candles[timeframe])
