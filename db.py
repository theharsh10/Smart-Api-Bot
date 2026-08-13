"""
Phase 1 — database engine/session management.
"""

from __future__ import annotations

from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config.settings import settings
from database.models import Base

_engine = create_engine(
    settings.database.url,
    connect_args={"check_same_thread": False} if "sqlite" in settings.database.url else {},
)
SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)


def init_db() -> None:
    """Create all tables if they don't already exist. Safe to call repeatedly."""
    Base.metadata.create_all(bind=_engine)


@contextmanager
def get_session():
    """
    Usage:
        with get_session() as session:
            session.add(obj)
    Commits on clean exit, rolls back on exception, always closes.
    """
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
