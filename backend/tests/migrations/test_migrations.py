"""Migration smoke tests against a temporary SQLite database.

These prove a fresh database upgrades to head, that the SQLite pragmas
(foreign keys + WAL) are active on app connections, and that upgrade →
downgrade → upgrade round-trips cleanly.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    # env.py reads GRE_DATABASE_URL / -x db_url; pass via cmd_opts x argument.
    cfg.cmd_opts = type("O", (), {"x": [f"db_url={db_url}"]})()  # type: ignore[assignment]
    return cfg


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'migrate.db'}"


def test_fresh_database_upgrades_to_head(db_url: str) -> None:
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    engine.dispose()

    head = ScriptDirectory.from_config(cfg).get_current_head()
    assert version == head


def test_sqlite_pragmas_are_configured(db_url: str) -> None:
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "head")

    # Use the application engine so the connect-time pragma listener runs.
    import os

    os.environ["GRE_DATABASE_URL"] = db_url
    from app.config import get_settings
    from app.db.session import create_app_engine

    get_settings.cache_clear()
    engine = create_app_engine(get_settings())
    try:
        with engine.connect() as conn:
            fk = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
            journal = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
        assert fk == 1
        assert str(journal).lower() == "wal"
    finally:
        engine.dispose()
        os.environ.pop("GRE_DATABASE_URL", None)
        get_settings.cache_clear()


def test_upgrade_downgrade_roundtrip(db_url: str) -> None:
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    engine.dispose()
    assert version == ScriptDirectory.from_config(cfg).get_current_head()
