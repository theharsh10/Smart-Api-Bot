"""
Phase 4 — Historical candle data via Angel One SmartAPI REST.

Used for: indicator warm-up on startup, and as the data source for
the backtesting engine (Phase 13). Enforces IST-aware timestamps and
never silently fabricates missing candles.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from auth.angel_auth import AngelSession
from utils.logger import get_logger
from utils.time_utils import IST

log = get_logger(__name__)

# Angel One's own interval strings for getCandleData
INTERVAL_MAP = {
    "1m": "ONE_MINUTE",
    "5m": "FIVE_MINUTE",
    "15m": "FIFTEEN_MINUTE",
}


class HistoricalDataError(Exception):
    pass


@dataclass
class HistoricalDataClient:
    session: AngelSession

    def fetch_candles(
        self,
        exchange: str,
        symbol_token: str,
        timeframe: str,
        from_date: datetime,
        to_date: datetime,
    ) -> pd.DataFrame:
        """
        Returns a DataFrame indexed by IST timestamp with columns:
        open, high, low, close, volume — sorted ascending, no duplicates.
        """
        if timeframe not in INTERVAL_MAP:
            raise ValueError(f"Unsupported timeframe '{timeframe}'. Use one of {list(INTERVAL_MAP)}.")

        params = {
            "exchange": exchange,
            "symboltoken": symbol_token,
            "interval": INTERVAL_MAP[timeframe],
            "fromdate": from_date.strftime("%Y-%m-%d %H:%M"),
            "todate": to_date.strftime("%Y-%m-%d %H:%M"),
        }

        try:
            resp = self.session.client.getCandleData(params)
        except Exception as exc:
            log.error("Historical data request failed for token=%s tf=%s", symbol_token, timeframe)
            raise HistoricalDataError("getCandleData request failed.") from exc

        if not resp or not resp.get("status"):
            reason = (resp or {}).get("message", "unknown error")
            raise HistoricalDataError(f"getCandleData rejected: {reason}")

        rows = resp.get("data") or []
        if not rows:
            log.warning("No historical candles returned for token=%s tf=%s range=%s..%s",
                        symbol_token, timeframe, from_date, to_date)
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

        df = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.tz_convert(IST)
        df = df.drop_duplicates(subset="timestamp").sort_values("timestamp")
        df = df.set_index("timestamp")
        for col in ("open", "high", "low", "close", "volume"):
            df[col] = pd.to_numeric(df[col])
        return df
