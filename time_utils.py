"""
IST-aware time helpers. Every market-time decision in this system must
go through here — never use naive datetime.now() or the host machine's
local timezone (spec sections 88-89).
"""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    return datetime.now(IST)


def is_market_open(now: datetime | None = None,
                    open_time: time = time(9, 15),
                    close_time: time = time(15, 30)) -> bool:
    now = now or now_ist()
    if now.weekday() >= 5:  # Sat/Sun
        return False
    return open_time <= now.time() <= close_time


def minutes_since_open(now: datetime | None = None,
                        open_time: time = time(9, 15)) -> float:
    now = now or now_ist()
    open_dt = now.replace(
        hour=open_time.hour, minute=open_time.minute, second=0, microsecond=0
    )
    return (now - open_dt).total_seconds() / 60.0


def is_past(now: datetime, cutoff: time) -> bool:
    return now.time() >= cutoff
