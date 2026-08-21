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
    UnderstandingAttempt,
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


def _attempt(word_id: int, **kw: object) -> UnderstandingAttempt:
    base: dict[str, object] = {
        "word_id": word_id,
        "idempotency_key": f"attempt-{word_id}-{kw.get('understanding_text', 'to lessen')}",
        "understanding_text": "to lessen",
        "judge_grade": Rating.good.value,
        "graded": True,
        "confidence": 0.9,
        "judge_model": "fake",
        "judge_prompt_version": "judge-prompt-1",
        "judge_schema_version": "judge-schema-1",
        "judge_rubric_version": "judge-rubric-1",
        "reviewed_at": dt.datetime(2026, 1, 15, tzinfo=UTC),
    }
    base.update(kw)
    return UnderstandingAttempt(**base)  # type: ignore[arg-type]


def test_understanding_attempt_records_grade_and_provenance(db: Session) -> None:
    word = _word(db)
    db.add(_attempt(word.id))
    db.commit()
    a = db.scalars(select(UnderstandingAttempt)).one()
    assert a.judge_grade == Rating.good.value
    assert a.graded is True
    assert a.judge_prompt_version == "judge-prompt-1"
    assert a.judge_rubric_version == "judge-rubric-1"
    # No human override -> effective grade is the judge grade.
    assert a.effective_grade == Rating.good.value


def test_human_override_wins_over_judge_grade(db: Session) -> None:
    word = _word(db)
    a = _attempt(word.id, judge_grade=Rating.good.value)
    db.add(a)
    db.commit()
    # A human corrects the grade down to 'again'.
    a.human_override_grade = Rating.again.value
    db.commit()
    db.expire_all()
    reloaded = db.scalars(select(UnderstandingAttempt)).one()
    assert reloaded.judge_grade == Rating.good.value  # judge grade preserved
    assert reloaded.human_override_grade == Rating.again.value
    assert reloaded.effective_grade == Rating.again.value  # override is authoritative


def test_ungraded_attempt_has_null_grade(db: Session) -> None:
    word = _word(db)
    db.add(
        _attempt(
            word.id,
            judge_grade=None,
            graded=False,
            confidence=None,
            judge_model=None,
        )
    )
    db.commit()
    a = db.scalars(select(UnderstandingAttempt)).one()
    assert a.graded is False
    assert a.judge_grade is None
    assert a.effective_grade is None


def test_attempts_are_append_only_multiple_rows(db: Session) -> None:
    word = _word(db)
    db.add(_attempt(word.id, understanding_text="try 1", judge_grade=Rating.again.value))
    db.commit()
    db.add(_attempt(word.id, understanding_text="try 2", judge_grade=Rating.good.value))
    db.commit()
    # Both attempts persist as distinct rows (append-only history).
    count = db.scalar(select(func.count()).select_from(UnderstandingAttempt))
    assert count == 2


def test_attempt_grade_out_of_range_is_rejected(db: Session) -> None:
    word = _word(db)
    db.add(_attempt(word.id, judge_grade=9))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
