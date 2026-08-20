"""Learner-model tests: append-only reviews, unique idempotency, RESTRICT."""

from __future__ import annotations

import datetime as dt

import pytest
from app.catalog.models import Source, Word
from app.learning.models import (
    LearnerSettings,
    Note,
    Rating,
    ReviewEvent,
    SchedulerState,
    StudySession,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

UTC = dt.UTC


def _word(db: Session, slug: str = "abate") -> Word:
    src = db.scalars(select(Source)).first()
    if src is None:
        src = Source(
            name="Fixture",
            kind="catalog",
            license="CC0-1.0",
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        )
        db.add(src)
        db.flush()
    word = Word(
        source_id=src.id, slug=slug, word=slug, normalized=slug, group_number=1, is_active=True
    )
    db.add(word)
    db.flush()
    return word


def test_learner_settings_defaults(db: Session) -> None:
    settings = LearnerSettings()
    db.add(settings)
    db.commit()
    loaded = db.scalars(select(LearnerSettings)).one()
    assert loaded.timezone == "UTC"
    assert loaded.daily_new_limit == 10
    assert loaded.scheduler_algorithm == "fsrs"


def test_review_idempotency_key_is_unique(db: Session) -> None:
    word = _word(db)
    db.add(
        ReviewEvent(
            word_id=word.id,
            idempotency_key="key-1",
            rating=Rating.good.value,
            mode="learn",
        )
    )
    db.commit()

    db.add(
        ReviewEvent(
            word_id=word.id,
            idempotency_key="key-1",
            rating=Rating.again.value,
            mode="recall",
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    assert db.scalar(select(func.count()).select_from(ReviewEvent)) == 1


def test_review_events_are_append_only_in_practice(db: Session) -> None:
    """Multiple graded reviews for one word accumulate as distinct rows."""
    word = _word(db)
    session = StudySession(kind="review")
    db.add(session)
    db.flush()
    for i, rating in enumerate([Rating.again, Rating.good, Rating.easy]):
        db.add(
            ReviewEvent(
                word_id=word.id,
                session_id=session.id,
                idempotency_key=f"k-{i}",
                rating=rating.value,
                mode="recall",
                reviewed_at=dt.datetime(2026, 1, 1, 12, i, tzinfo=UTC),
            )
        )
    db.commit()
    rows = db.scalars(select(ReviewEvent).order_by(ReviewEvent.reviewed_at)).all()
    assert [r.rating for r in rows] == [1, 3, 4]


def test_rating_check_constraint(db: Session) -> None:
    word = _word(db)
    db.add(ReviewEvent(word_id=word.id, idempotency_key="bad", rating=9, mode="learn"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_word_with_scheduler_state_cannot_be_deleted(db: Session) -> None:
    """RESTRICT guards learner state against hard word deletion."""
    word = _word(db)
    db.add(SchedulerState(word_id=word.id, state="learning"))
    db.commit()

    db.delete(db.get(Word, word.id))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert db.get(Word, word.id) is not None


def test_scheduler_state_one_per_word(db: Session) -> None:
    word = _word(db)
    db.add(SchedulerState(word_id=word.id, state="new"))
    db.commit()
    db.add(SchedulerState(word_id=word.id, state="review"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_note_attaches_to_word(db: Session) -> None:
    word = _word(db)
    db.add(Note(word_id=word.id, body="tricky one"))
    db.commit()
    note = db.scalars(select(Note)).one()
    assert note.body == "tricky one"
    assert note.word_id == word.id
