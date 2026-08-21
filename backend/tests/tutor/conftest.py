"""Fake LLM client + seeded catalog for bounded-graph tests (P4-005, M4-007).

The fake implements the shared :class:`~app.tutor.llm.LlmClient` seam and does no
network I/O. It is driven by a scripted list of turns, so each test pins the
exact model behavior (final answer, tool request, malformed output, etc.).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.enrichment.pipeline import EnrichmentSources, enrich_all
from app.tutor.llm import ToolRequest, ToolTurn
from langchain_core.messages import BaseMessage
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
CATALOG = FIXTURES / "vocabulary.json"
WIKTIONARY = FIXTURES / "wiktionary.jsonl"
OEWN = FIXTURES / "oewn.json"

T = TypeVar("T", bound=BaseModel)


class FakeLlm:
    """A scripted, deterministic :class:`~app.tutor.llm.LlmClient`.

    ``turns`` may be ToolTurn instances or callables taking the running message
    list and returning a ToolTurn (so a turn can react to the transcript, e.g.
    produce a final answer after seeing a tool result). ``generate_with_tools``
    consumes turns in order; ``structured`` is unused by the generation-tutor
    tests (the tutor parses the graph's final text), so it returns ``None`` by
    default and can be overridden per test if needed.
    """

    def __init__(self, turns: list[ToolTurn | Callable[[list[BaseMessage]], ToolTurn]]) -> None:
        self._turns = list(turns)
        self.calls: list[list[BaseMessage]] = []

    def generate_with_tools(
        self, messages: list[BaseMessage], tool_schemas: list[dict[str, object]]
    ) -> ToolTurn:
        self.calls.append(list(messages))
        if not self._turns:
            # Default to a benign final answer if the script is exhausted.
            return ToolTurn(text='{"explanation": "fallback"}')
        turn = self._turns.pop(0)
        if callable(turn):
            return turn(messages)
        return turn

    def structured(self, messages: list[BaseMessage], schema: type[T]) -> T | None:
        return None


def final(text: str) -> ToolTurn:
    return ToolTurn(text=text)


def call(name: str, **args: object) -> ToolTurn:
    return ToolTurn(text="", tool_request=ToolRequest(name=name, arguments=dict(args)))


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
