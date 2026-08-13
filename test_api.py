import os
import tempfile
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    monkeypatch.setenv("API_AUTH_TOKEN", "test-token-123")

    import importlib
    import config.settings as settings_mod
    importlib.reload(settings_mod)
    import database.db as db_mod
    importlib.reload(db_mod)
    import api.auth as auth_mod
    importlib.reload(auth_mod)
    import api.app as app_mod
    importlib.reload(app_mod)

    db_mod.init_db()

    with TestClient(app_mod.app) as c:
        yield c, db_mod, settings_mod

    os.remove(path)


AUTH = {"Authorization": "Bearer test-token-123"}


def test_status_requires_auth(client):
    c, _, _ = client
    resp = c.get("/status")
    assert resp.status_code == 401


def test_status_with_valid_token(client):
    c, _, _ = client
    resp = c.get("/status", headers=AUTH)
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "PAPER"
    assert body["emergency_stop"] is False


def test_status_wrong_token_rejected(client):
    c, _, _ = client
    resp = c.get("/status", headers={"Authorization": "Bearer wrong"})
    assert resp.status_code == 401


def test_device_registration(client):
    c, db_mod, _ = client
    resp = c.post(
        "/devices/register",
        json={"push_token": "ExponentPushToken[abc123]", "platform": "android"},
        headers=AUTH,
    )
    assert resp.status_code == 200
    assert resp.json()["registered"] is True

    from database.models import Device
    with db_mod.get_session() as db:
        assert db.query(Device).count() == 1


def test_device_registration_rejects_bad_platform(client):
    c, _, _ = client
    resp = c.post(
        "/devices/register",
        json={"push_token": "ExponentPushToken[abc]", "platform": "windows"},
        headers=AUTH,
    )
    assert resp.status_code == 400


def test_pending_approval_lifecycle(client):
    c, db_mod, settings_mod = client
    from database.models import PendingOrderApproval
    from utils.time_utils import now_ist

    with db_mod.get_session() as db:
        db.add(PendingOrderApproval(
            signal_id=1, direction="CE", strike=24000, expiry="28NOV2024",
            entry_price=150.0, stop_loss=120.0, target=210.0, quantity=75,
            signal_score=91, reasoning="Strong bullish setup",
            status="PENDING", created_at=now_ist(),
            expires_at=now_ist() + timedelta(minutes=2),
        ))

    resp = c.get("/approvals/pending", headers=AUTH)
    assert resp.status_code == 200
    approvals = resp.json()
    assert len(approvals) == 1
    approval_id = approvals[0]["id"]

    resp = c.post(f"/approvals/{approval_id}/decision", json={"approve": True}, headers=AUTH)
    assert resp.status_code == 200
    assert resp.json()["status"] == "APPROVED"

    # Second decision on the same approval must be rejected (already resolved)
    resp = c.post(f"/approvals/{approval_id}/decision", json={"approve": False}, headers=AUTH)
    assert resp.status_code == 409

    resp = c.get("/approvals/pending", headers=AUTH)
    assert resp.json() == []  # no longer pending


def test_pending_approval_expires(client):
    c, db_mod, _ = client
    from database.models import PendingOrderApproval
    from utils.time_utils import now_ist

    with db_mod.get_session() as db:
        db.add(PendingOrderApproval(
            signal_id=2, direction="PE", strike=24100, expiry="28NOV2024",
            entry_price=130.0, stop_loss=100.0, target=190.0, quantity=75,
            signal_score=88, reasoning="Strong bearish setup",
            status="PENDING", created_at=now_ist() - timedelta(minutes=5),
            expires_at=now_ist() - timedelta(minutes=3),  # already expired
        ))

    resp = c.get("/approvals/pending", headers=AUTH)
    assert resp.json() == []  # expired ones are filtered out automatically


def test_emergency_stop_lifecycle(client):
    c, _, _ = client

    resp = c.get("/status", headers=AUTH)
    assert resp.json()["emergency_stop"] is False

    resp = c.post("/emergency-stop", json={"confirm": True}, headers=AUTH)
    assert resp.status_code == 200
    assert resp.json()["emergency_stop"] is True

    resp = c.get("/status", headers=AUTH)
    assert resp.json()["emergency_stop"] is True

    resp = c.post("/emergency-stop/clear", headers=AUTH)
    assert resp.json()["emergency_stop"] is False

    resp = c.get("/status", headers=AUTH)
    assert resp.json()["emergency_stop"] is False


def test_emergency_stop_requires_explicit_confirm(client):
    c, _, _ = client
    resp = c.post("/emergency-stop", json={"confirm": False}, headers=AUTH)
    assert resp.status_code == 400


def test_candles_endpoint_validates_timeframe(client):
    c, _, _ = client
    resp = c.get("/candles?timeframe=3m", headers=AUTH)
    assert resp.status_code == 400
