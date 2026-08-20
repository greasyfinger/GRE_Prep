"""Fixtures for analytics tests: a populated catalog with some real progress."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.learning.clock import FixedClock
from app.learning.models import Rating
from app.learning.service import StudyService
from sqlalchemy import select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"
UTC = dt.UTC


@pytest.fixture
def populated(db: Session) -> Session:
    import_from_adapter(db, FileCatalogAdapter(VALID))
    db.commit()
    return db


@pytest.fixture
def populated_with_progress(populated: Session) -> tuple[Session, int]:
    """Introduce a handful of words via the real study service.

    Returns the session and the number of words introduced, so tests can assert
    analytics reconciles with the append-only review history rather than a
    hand-set count.
    """
    db = populated
    clock = FixedClock(dt.datetime(2026, 1, 5, 12, 0, tzinfo=UTC))
    service = StudyService(db, clock=clock)
    words = list(db.scalars(select(Word).order_by(Word.group_number, Word.id)))
    introduced = 0
    ratings = [Rating.good, Rating.easy, Rating.good, Rating.hard, Rating.again]
    for i, word in enumerate(words[:5]):
        service.submit_review(
            word_id=word.id,
            rating=ratings[i % len(ratings)],
            idempotency_key=f"seed-{word.id}",
            mode="learn",
        )
        introduced += 1
    db.commit()
    return db, introduced
