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
from app.tutor.judge_schemas import JudgeGrade, JudgeVerdict, ungraded_meta
from app.tutor.judge_service import JudgeResult
from sqlalchemy import select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"
UTC = dt.UTC

_RATING_TO_GRADE = {
    Rating.again: JudgeGrade.again,
    Rating.hard: JudgeGrade.hard,
    Rating.good: JudgeGrade.good,
    Rating.easy: JudgeGrade.easy,
}


class _RatingJudge:
    """Test judge that grades every attempt to a caller-chosen Rating.

    Lets analytics/operations tests seed a known review history through the real
    judge-driven StudyService without a model.
    """

    def __init__(self, grade: JudgeGrade) -> None:
        self._grade = grade

    def grade(self, *, word_id: int, understanding: str) -> JudgeResult:
        return JudgeResult(
            graded=True,
            verdict=JudgeVerdict(
                grade=self._grade,
                correction="",
                confidence=0.9,
                meta=ungraded_meta(model="fake", model_revision="rev-1", quantization="q4"),
            ),
        )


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
    words = list(db.scalars(select(Word).order_by(Word.group_number, Word.id)))
    introduced = 0
    ratings = [Rating.good, Rating.easy, Rating.good, Rating.hard, Rating.again]
    for i, word in enumerate(words[:5]):
        rating = ratings[i % len(ratings)]
        service = StudyService(
            db,
            clock=clock,
            judge=_RatingJudge(_RATING_TO_GRADE[rating]),  # type: ignore[arg-type]
        )
        service.submit_review(
            word_id=word.id,
            understanding_text=f"understanding for word {word.id}",
            idempotency_key=f"seed-{word.id}",
            mode="learn",
        )
        introduced += 1
    db.commit()
    return db, introduced


def submit_graded_review(
    db: Session,
    clock: FixedClock,
    *,
    word_id: int,
    rating: Rating,
    idempotency_key: str,
    mode: str = "learn",
    session_id: int | None = None,
) -> None:
    """Seed one judge-graded review at ``rating`` through the real StudyService.

    Test helper: analytics tests want a known grade in the history; the real
    service is judge-driven, so we inject a judge that grades to ``rating``.
    """
    service = StudyService(db, clock=clock, judge=_RatingJudge(_RATING_TO_GRADE[rating]))  # type: ignore[arg-type]
    service.submit_review(
        word_id=word_id,
        understanding_text=f"understanding {word_id} {idempotency_key}",
        idempotency_key=idempotency_key,
        mode=mode,
        session_id=session_id,
    )
