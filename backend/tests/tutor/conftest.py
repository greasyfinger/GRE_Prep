"""Fake tutor model + seeded catalog for bounded-graph tests (P4-005).

The fake model is fully deterministic and does no network I/O. It is driven by
a scripted list of turns, so each test pins the exact model behavior (final
answer, tool request, malformed output, etc.).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.enrichment.pipeline import EnrichmentSources, enrich_all
from app.tutor.model import ModelMessage, ModelTurn, ToolCall
from sqlalchemy import select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
CATALOG = FIXTURES / "vocabulary.json"
WIKTIONARY = FIXTURES / "wiktionary.jsonl"
OEWN = FIXTURES / "oewn.json"


class FakeModel:
    """A scripted, deterministic TutorModel.

    ``turns`` may be ModelTurn instances or callables taking the running
    message list and returning a ModelTurn (so a turn can react to the
    transcript, e.g. produce a final answer after seeing a tool result).
    """

    def __init__(self, turns: list[ModelTurn | Callable[[list[ModelMessage]], ModelTurn]]) -> None:
        self._turns = list(turns)
        self.calls: list[list[ModelMessage]] = []

    def generate(self, messages: list[ModelMessage]) -> ModelTurn:
        self.calls.append(list(messages))
        if not self._turns:
            # Default to a benign final answer if the script is exhausted.
            return ModelTurn(text='{"explanation": "fallback"}')
        turn = self._turns.pop(0)
        if callable(turn):
            return turn(messages)
        return turn


def final(text: str) -> ModelTurn:
    return ModelTurn(text=text)


def call(name: str, **args: object) -> ModelTurn:
    return ModelTurn(text="", tool_call=ToolCall(name=name, arguments=dict(args)))


@pytest.fixture
def seeded(db: Session) -> Session:
    import_from_adapter(db, FileCatalogAdapter(CATALOG))
    db.commit()
    sources = EnrichmentSources.from_files(
        wiktionary_path=WIKTIONARY,
        oewn_path=OEWN,
        source_version="fixture-2026.01",
        retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
    )
    enrich_all(db, sources)
    db.commit()
    return db


@pytest.fixture
def word_id(seeded: Session) -> int:
    return seeded.scalars(select(Word).where(Word.slug == "abate")).one().id
