"""Engine and session management.

A single engine is created per configured database URL. For SQLite we enable
foreign-key enforcement and WAL journaling via a connect-time event so the
constraints declared on models are actually enforced.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_engine_url: str | None = None


def _configure_sqlite(dbapi_connection: Any, _record: Any) -> None:
    """Apply per-connection SQLite pragmas (foreign keys + WAL)."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()


def create_app_engine(settings: Settings) -> Engine:
    """Create a new engine for the given settings (not cached)."""
    connect_args: dict[str, Any] = {}
    if settings.is_sqlite:
        # Allow use across FastAPI's threadpool; still one logical connection.
        connect_args["check_same_thread"] = False
    engine = create_engine(
        settings.database_url,
        future=True,
        echo=False,
        connect_args=connect_args,
    )
    if settings.is_sqlite:
        event.listen(engine, "connect", _configure_sqlite)
    return engine


def get_engine() -> Engine:
    """Return the process-wide engine, creating it on first use."""
    global _engine, _session_factory, _engine_url
    settings = get_settings()
    if _engine is None or _engine_url != settings.database_url:
        _engine = create_app_engine(settings)
        _session_factory = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
        _engine_url = settings.database_url
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def get_session() -> Iterator[Session]:
    """FastAPI dependency yielding a session with commit/rollback handling."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def reset_engine_state() -> None:
    """Dispose and clear the cached engine (used by tests)."""
    global _engine, _session_factory, _engine_url
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
    _engine_url = None


def all_table_names() -> Sequence[str]:
    """Return metadata table names (imports models to populate metadata)."""
    from app.db import models  # noqa: F401  (registers models on Base.metadata)
    from app.db.base import Base

    return list(Base.metadata.tables.keys())
