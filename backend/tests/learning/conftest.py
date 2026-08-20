"""Helpers for learning-domain tests: a populated catalog + a scheduling harness."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.learning.clock import FixedClock
from app.learning.models import CardState, Rating, SchedulerState
from app.learning.scheduler import FsrsSchedulerAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

# Re-exported for test modules (`from .conftest import ...`).
__all__ = ["CardState", "Rating", "SchedulerState", "introduce", "schedule", "words_by_slug"]

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"
UTC = dt.UTC


@pytest.fixture
def populated(db: Session) -> Session:
    import_from_adapter(db, FileCatalogAdapter(VALID))
    db.commit()
    return db


def words_by_slug(db: Session) -> dict[str, Word]:
    return {w.slug: w for w in db.scalars(select(Word))}


def introduce(
    db: Session,
    word: Word,
    rating: Rating,
    *,
    at: dt.datetime,
) -> SchedulerState:
    adapter = FsrsSchedulerAdapter(clock=FixedClock(at))
    state = adapter.introduce(word_id=word.id, rating=rating, reviewed_at=at)
    db.add(state)
    db.commit()
    return state


def schedule(
    db: Session,
    word: Word,
    *,
    state: str,
    due: dt.datetime | None,
) -> SchedulerState:
    """Create a scheduler state with an explicit lifecycle state and due instant.

    Deterministic: does not depend on FSRS interval lengths, so pile/queue tests
    can place a card in an exact position (overdue, due-today, future) reliably.
    """
    row = SchedulerState(
        word_id=word.id,
        state=state,
        due=due,
        reps=1,
        lapses=0,
        stability=10.0,
        difficulty=5.0,
        algorithm="fsrs",
        algorithm_version="4.1.2",
        introduced_at=due,
    )
    db.add(row)
    db.commit()
    return row
