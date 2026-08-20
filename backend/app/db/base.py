"""Declarative base for all ORM models.

Models in other modules inherit from :class:`Base`. Keeping the base in its own
module avoids import cycles between the engine/session setup and model modules,
and gives Alembic a single ``target_metadata`` to autogenerate against.
"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for ORM models."""
