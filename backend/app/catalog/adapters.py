"""Acquisition stage: source adapters.

An adapter is responsible only for *fetching* raw bytes/JSON from some origin
and *validating* it against the source contract (:class:`SourceDocument`). It
does not normalize or touch the database. This keeps acquisition swappable: a
fixture file today, a live HTTP snapshot later, behind the same protocol.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from app.catalog.source_schema import SourceDocument


class CatalogSourceAdapter(Protocol):
    """Fetches and validates a raw catalog document from some origin."""

    name: str

    def fetch(self) -> SourceDocument:
        """Return a validated source document (raises on malformed input)."""
        ...


class FileCatalogAdapter:
    """Adapter that reads a catalog document from a local JSON file.

    Used for the committed deterministic fixtures and any pinned local
    snapshot. Validation happens here so malformed input is rejected before
    any normalization or database work begins.
    """

    def __init__(self, path: str | Path, name: str = "file") -> None:
        self.path = Path(path)
        self.name = name

    def fetch(self) -> SourceDocument:
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        # Validation: a ValidationError here means we never partially populate.
        return SourceDocument.model_validate(raw)
