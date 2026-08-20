"""Alembic migration environment.

The database URL comes from application settings (``GRE_DATABASE_URL``) rather
than ``alembic.ini`` so migrations always target the same database the app
uses. SQLite requires batch mode for ALTER operations and per-connection
foreign-key enforcement.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from app.config import get_settings
from app.db import models
from app.db.base import Base
from app.db.session import create_app_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    # Allow an explicit override via alembic -x db_url=... for tooling.
    x_args = context.get_x_argument(as_dictionary=True)
    if "db_url" in x_args:
        return x_args["db_url"]
    return get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    settings = get_settings()
    engine = create_app_engine(settings)
    with engine.connect() as connection:
        if settings.is_sqlite:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        # SQLAlchemy 2.0 future engines do not autocommit; ensure the version
        # stamp and any DDL are persisted (SQLite treats DDL as
        # non-transactional, so begin_transaction alone may not commit it).
        connection.commit()
    engine.dispose()


# Ensure any override URL is used by create_app_engine indirectly: if an -x
# db_url is provided we set it on settings' env before engine creation.
def _apply_url_override() -> None:
    x_args = context.get_x_argument(as_dictionary=True)
    if "db_url" in x_args:
        import os

        os.environ["GRE_DATABASE_URL"] = x_args["db_url"]
        get_settings.cache_clear()


_apply_url_override()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
