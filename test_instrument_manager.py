import json
from unittest.mock import patch, MagicMock

import pytest

from instruments.instrument_manager import InstrumentManager, InstrumentMasterError


SAMPLE_MASTER = [
    {
        "token": "26000",
        "symbol": "NIFTY",
        "name": "NIFTY",
        "exch_seg": "NSE",
        "instrumenttype": "",
    },
    {
        "token": "50001",
        "symbol": "NIFTY28NOV2024CE24000",
        "name": "NIFTY",
        "exch_seg": "NFO",
        "instrumenttype": "OPTIDX",
        "expiry": "28NOV2024",
        "strike": "2400000",  # Angel stores strike * 100
        "lotsize": "25",
    },
    {
        "token": "50002",
        "symbol": "NIFTY28NOV2024PE24000",
        "name": "NIFTY",
        "exch_seg": "NFO",
        "instrumenttype": "OPTIDX",
        "expiry": "28NOV2024",
        "strike": "2400000",
        "lotsize": "25",
    },
    {
        "token": "50003",
        "symbol": "NIFTY05DEC2024CE24000",
        "name": "NIFTY",
        "exch_seg": "NFO",
        "instrumenttype": "OPTIDX",
        "expiry": "05DEC2024",
        "strike": "2400000",
        "lotsize": "25",
    },
]


@pytest.fixture()
def manager(tmp_path, monkeypatch):
    import instruments.instrument_manager as im

    monkeypatch.setattr(im, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(im, "CACHE_FILE", tmp_path / "instrument_master.json")

    mgr = InstrumentManager()
    mgr._raw = SAMPLE_MASTER  # skip network entirely
    return mgr


def test_get_spot_token(manager):
    assert manager.get_spot_token("NIFTY", "NSE") == "26000"


def test_list_option_expiries_sorted(manager):
    expiries = manager.list_option_expiries("NIFTY")
    assert expiries == ["28NOV2024", "05DEC2024"]


def test_nearest_expiry(manager):
    assert manager.nearest_expiry("NIFTY") == "28NOV2024"


def test_get_option_contract_found(manager):
    contract = manager.get_option_contract(
        strike=24000, option_type="CE", expiry="28NOV2024"
    )
    assert contract.token == "50001"
    assert contract.option_type == "CE"
    assert contract.strike == 24000.0
    assert contract.lot_size == 25


def test_get_option_contract_not_found_raises(manager):
    with pytest.raises(InstrumentMasterError):
        manager.get_option_contract(strike=99999, option_type="CE", expiry="28NOV2024")


def test_calculate_atm_strike_rounds_to_step():
    assert InstrumentManager.calculate_atm_strike(24032) == 24050
    assert InstrumentManager.calculate_atm_strike(24010) == 24000


def test_download_falls_back_to_stale_cache_on_network_failure(tmp_path, monkeypatch):
    import instruments.instrument_manager as im

    cache_file = tmp_path / "instrument_master.json"
    cache_file.write_text(json.dumps(SAMPLE_MASTER))
    monkeypatch.setattr(im, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(im, "CACHE_FILE", cache_file)

    mgr = InstrumentManager()
    with patch("instruments.instrument_manager.requests.get", side_effect=ConnectionError("no net")):
        mgr.load(force_refresh=True)

    assert mgr._raw == SAMPLE_MASTER


def test_download_raises_when_no_cache_and_network_fails(tmp_path, monkeypatch):
    import instruments.instrument_manager as im

    monkeypatch.setattr(im, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(im, "CACHE_FILE", tmp_path / "does_not_exist.json")

    mgr = InstrumentManager()
    with patch("instruments.instrument_manager.requests.get", side_effect=ConnectionError("no net")):
        with pytest.raises(InstrumentMasterError):
            mgr.load(force_refresh=True)
