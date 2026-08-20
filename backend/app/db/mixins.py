"""Reusable ORM mixins and column types."""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import DateTime, String, TypeDecorator
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import Mapped, mapped_column


def utcnow() -> dt.datetime:
    """Timezone-aware current UTC time (all timestamps are UTC internally)."""
    return dt.datetime.now(dt.UTC)


class UtcDateTime(TypeDecorator[dt.datetime]):
    """A DateTime that stores/returns timezone-aware UTC instants.

    SQLite does not preserve timezone information, so a naive value read back
    would break aware/naive comparisons. This decorator normalizes on the way
    in (convert to UTC) and coerces naive values to UTC on the way out, so all
    application code sees aware UTC datetimes regardless of backend.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: dt.datetime | None, dialect: Dialect) -> dt.datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetime passed to a UTC column; provide tzinfo")
        return value.astimezone(dt.UTC)

    def process_result_value(
        self, value: dt.datetime | None, dialect: Dialect
    ) -> dt.datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=dt.UTC)
        return value.astimezone(dt.UTC)

    def process_literal_param(self, value: Any, dialect: Dialect) -> str:  # pragma: no cover
        return str(value)

    @property
    def python_type(self) -> type[dt.datetime]:  # pragma: no cover
        return dt.datetime


class TimestampMixin:
    """created_at / updated_at columns stored as UTC."""

    created_at: Mapped[dt.datetime] = mapped_column(UtcDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UtcDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class ProvenanceMixin:
    """Normalized provenance carried by every curated factual record.

    Mirrors ``docs/SOURCES.md`` -> Normalized provenance so any imported or
    enriched fact retains source, version, license, retrieval time, revision,
    content hash, and extractor version.
    """

    source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    license: Mapped[str] = mapped_column(String(100), nullable=False)
    license_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    retrieved_at: Mapped[dt.datetime] = mapped_column(UtcDateTime(), nullable=False)
    source_revision: Mapped[str | None] = mapped_column(String(200), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    normalizer_version: Mapped[str] = mapped_column(String(100), nullable=False)
