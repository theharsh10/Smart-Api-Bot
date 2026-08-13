"""
Phase 3 — Instrument master manager.

Angel One publishes a full instrument master (all NSE/MCX/BSE/NFO
contracts) as a public JSON file. This module downloads it, caches it
locally, and resolves NIFTY option tokens by expiry/strike/type at
runtime. Tokens must never be hardcoded (spec section 16).

The published file is large (~tens of MB); we cache to disk and only
re-download when the cache is missing or stale (configurable TTL).
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import requests

from utils.logger import get_logger

log = get_logger(__name__)

# Official Angel One instrument master endpoint.
INSTRUMENT_MASTER_URL = (
    "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
)

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"
CACHE_FILE = CACHE_DIR / "instrument_master.json"
CACHE_TTL_SECONDS = 24 * 60 * 60  # refresh once a day


class InstrumentMasterError(Exception):
    pass


@dataclass(frozen=True)
class OptionContract:
    token: str
    symbol: str  # e.g. "NIFTY28NOV24CE24000"
    name: str  # e.g. "NIFTY"
    expiry: str  # e.g. "28NOV2024"
    strike: float
    option_type: str  # "CE" or "PE"
    lot_size: int
    exchange: str  # "NFO"


class InstrumentManager:
    def __init__(self, cache_ttl_seconds: int = CACHE_TTL_SECONDS):
        self.cache_ttl_seconds = cache_ttl_seconds
        self._raw: list[dict] | None = None

    # ------------------------------------------------------------------
    # Loading / caching
    # ------------------------------------------------------------------

    def load(self, force_refresh: bool = False) -> None:
        """Load the instrument master, using disk cache when fresh enough."""
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        if not force_refresh and self._cache_is_fresh():
            log.info("Loading instrument master from local cache.")
            self._raw = json.loads(CACHE_FILE.read_text())
            return

        log.info("Downloading fresh instrument master from Angel One.")
        try:
            resp = requests.get(INSTRUMENT_MASTER_URL, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            if CACHE_FILE.exists():
                log.warning(
                    "Instrument master download failed (%s); falling back to stale cache.",
                    exc,
                )
                self._raw = json.loads(CACHE_FILE.read_text())
                return
            raise InstrumentMasterError(
                "Could not download instrument master and no cache exists."
            ) from exc

        CACHE_FILE.write_text(json.dumps(data))
        self._raw = data
        log.info("Instrument master downloaded: %d instruments.", len(data))

    def _cache_is_fresh(self) -> bool:
        if not CACHE_FILE.exists():
            return False
        age = time.time() - CACHE_FILE.stat().st_mtime
        return age < self.cache_ttl_seconds

    def _ensure_loaded(self) -> list[dict]:
        if self._raw is None:
            self.load()
        return self._raw

    # ------------------------------------------------------------------
    # Resolution
    # ------------------------------------------------------------------

    def get_spot_token(self, symbol: str = "NIFTY", exchange: str = "NSE") -> str:
        """Resolve the index/equity token, e.g. NIFTY 50 spot on NSE."""
        rows = self._ensure_loaded()
        for row in rows:
            if (
                row.get("exch_seg") == exchange
                and row.get("symbol", "").upper() in (f"{symbol}-INDEX", symbol.upper())
                and row.get("name", "").upper() == symbol.upper()
            ):
                return row["token"]
        raise InstrumentMasterError(f"Spot token for {symbol} on {exchange} not found.")

    def list_option_expiries(self, name: str = "NIFTY") -> list[str]:
        """All available option expiries for the given underlying, nearest first."""
        rows = self._ensure_loaded()
        expiries = {
            row["expiry"]
            for row in rows
            if row.get("name", "").upper() == name.upper()
            and row.get("instrumenttype") == "OPTIDX"
        }
        return sorted(expiries, key=self._parse_expiry)

    def get_option_contract(
        self,
        strike: float,
        option_type: str,
        expiry: str,
        name: str = "NIFTY",
        exchange: str = "NFO",
    ) -> OptionContract:
        """
        Resolve a specific CE/PE contract token for a given strike + expiry.
        Raises if not found — callers must treat this as NO TRADE, never guess.
        """
        option_type = option_type.upper()
        if option_type not in ("CE", "PE"):
            raise ValueError("option_type must be CE or PE")

        # Symbol format is like "NIFTY28NOV24CE24000" — CE/PE sits right
        # before the trailing strike digits, not at the very end of the
        # string, so match with a regex instead of endswith().
        option_pattern = re.compile(rf"{option_type}\d+$")

        rows = self._ensure_loaded()
        for row in rows:
            if (
                row.get("name", "").upper() == name.upper()
                and row.get("exch_seg") == exchange
                and row.get("instrumenttype") == "OPTIDX"
                and row.get("expiry") == expiry
                and option_pattern.search(row.get("symbol", "").upper())
            ):
                try:
                    row_strike = float(row.get("strike", 0)) / 100.0  # Angel stores strike * 100
                except (TypeError, ValueError):
                    continue
                if abs(row_strike - strike) < 0.01:
                    return OptionContract(
                        token=row["token"],
                        symbol=row["symbol"],
                        name=row["name"],
                        expiry=row["expiry"],
                        strike=row_strike,
                        option_type=option_type,
                        lot_size=int(row.get("lotsize", 0)),
                        exchange=exchange,
                    )

        raise InstrumentMasterError(
            f"No {option_type} contract found for {name} strike={strike} expiry={expiry}."
        )

    def nearest_expiry(self, name: str = "NIFTY") -> str:
        expiries = self.list_option_expiries(name)
        if not expiries:
            raise InstrumentMasterError(f"No option expiries found for {name}.")
        return expiries[0]

    @staticmethod
    def calculate_atm_strike(spot_price: float, strike_step: float = 50.0) -> float:
        """Round spot price to the nearest strike (NIFTY steps in 50s)."""
        return round(spot_price / strike_step) * strike_step

    @staticmethod
    def _parse_expiry(expiry_str: str) -> date:
        # Angel One expiry format: "28NOV2024"
        return datetime.strptime(expiry_str, "%d%b%Y").date()
