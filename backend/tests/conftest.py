"""Shared pytest fixtures.

Tests run against a temporary SQLite database and a frozen, deterministic
configuration. The engine cache is reset around each test so a per-test
database URL takes effect.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.config import Settings, get_settings
from app.db import models as _models  # noqa: F401  (register models on metadata)
from app.db import session as db_session
from app.db.base import Base
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test.db"
    return Settings(
        env="test",
        database_url=f"sqlite:///{db_file}",
        cors_origins="http://localhost:5173",
    )


@pytest.fixture(autouse=True)
def _reset_engine() -> Iterator[None]:
    db_session.reset_engine_state()
    get_settings.cache_clear()
    yield
    db_session.reset_engine_state()
    get_settings.cache_clear()


@pytest.fixture
def engine(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    """A per-test engine with the full schema created (FK pragma enforced)."""
    monkeypatch.setenv("GRE_ENV", "test")
    monkeypatch.setenv("GRE_DATABASE_URL", settings.database_url)
    get_settings.cache_clear()
    db_session.reset_engine_state()
    eng = db_session.get_engine()
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session bound to the per-test engine for pure-DB (non-HTTP) tests."""
    factory = db_session.get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def app(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[FastAPI]:
    # Point global settings at the per-test database.
    monkeypatch.setenv("GRE_ENV", "test")
    monkeypatch.setenv("GRE_DATABASE_URL", settings.database_url)
    monkeypatch.setenv("GRE_CORS_ORIGINS", settings.cors_origins)
    get_settings.cache_clear()
    db_session.reset_engine_state()

    engine = db_session.get_engine()
    Base.metadata.create_all(engine)

    from app.main import create_app

    application = create_app(get_settings())
    yield application

    Base.metadata.drop_all(engine)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove ambient GRE_* env so tests are hermetic unless they set it."""
    for key in list(os.environ):
        if key.startswith("GRE_"):
            monkeypatch.delenv(key, raising=False)
