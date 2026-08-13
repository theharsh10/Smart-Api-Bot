import os
import tempfile

import pytest


@pytest.fixture()
def temp_db(monkeypatch):
    """Point settings.database.url at a throwaway sqlite file for this test."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")

    # Re-import modules fresh so they pick up the patched URL
    import importlib
    import config.settings as settings_mod
    importlib.reload(settings_mod)
    import database.db as db_mod
    importlib.reload(db_mod)

    db_mod.init_db()
    yield db_mod
    os.remove(path)


def test_init_db_creates_tables(temp_db):
    from sqlalchemy import inspect

    inspector = inspect(temp_db._engine)
    tables = set(inspector.get_table_names())
    expected = {
        "candles", "signals", "orders", "trades", "positions",
        "risk_events", "system_events", "daily_pnl", "errors", "backtest_results",
    }
    assert expected.issubset(tables)


def test_session_commit_and_rollback(temp_db):
    from database.models import SystemEvent

    with temp_db.get_session() as session:
        session.add(SystemEvent(event_type="TEST", details="hello"))

    with temp_db.get_session() as session:
        rows = session.query(SystemEvent).all()
        assert len(rows) == 1
        assert rows[0].event_type == "TEST"

    # rollback path: exception inside the context must not persist the row
    with pytest.raises(RuntimeError):
        with temp_db.get_session() as session:
            session.add(SystemEvent(event_type="SHOULD_NOT_PERSIST", details=""))
            raise RuntimeError("boom")

    with temp_db.get_session() as session:
        rows = session.query(SystemEvent).all()
        assert len(rows) == 1  # still just the first one
