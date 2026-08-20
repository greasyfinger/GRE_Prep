"""StudyService tests: idempotency correctness and safe error handling.

These cover the transactional review seam directly (not through HTTP): a
repeated key for the *same* word is a true idempotent replay, while a key
reused for a *different* word is a client error rather than a crash or a
silent cross-word swap.
"""

from __future__ import annotations

import datetime as dt

import pytest
from app.learning.clock import FixedClock
from app.learning.models import Rating, ReviewEvent
from app.learning.service import (
    IdempotencyConflictError,
    SessionNotFoundError,
    StudyService,
    WordNotFoundError,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .conftest import words_by_slug

UTC = dt.UTC
T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _service(db: Session) -> StudyService:
    return StudyService(db, clock=FixedClock(T0))


def test_same_word_same_key_is_idempotent_replay(populated: Session) -> None:
    words = words_by_slug(populated)
    svc = _service(populated)
    first = svc.submit_review(
        word_id=words["abate"].id, rating=Rating.good, idempotency_key="k1", mode="learn"
    )
    populated.commit()
    reps_after_first = first.state.reps

    second = svc.submit_review(
        word_id=words["abate"].id, rating=Rating.again, idempotency_key="k1", mode="learn"
    )
    populated.commit()

    assert second.created is False
    assert second.event.id == first.event.id
    # No extra schedule advance and only one event row.
    assert second.state.reps == reps_after_first
    assert populated.scalar(select(func.count()).select_from(ReviewEvent)) == 1


def test_reused_key_for_different_word_without_state_raises_conflict(populated: Session) -> None:
    """Regression: cross-word key reuse used to crash with AssertionError (500).

    The second word has no scheduler state, which previously tripped an
    ``assert state is not None`` in the replay path.
    """
    words = words_by_slug(populated)
    svc = _service(populated)
    svc.submit_review(
        word_id=words["abate"].id, rating=Rating.good, idempotency_key="dup", mode="learn"
    )
    populated.commit()

    with pytest.raises(IdempotencyConflictError):
        svc.submit_review(
            word_id=words["cogent"].id, rating=Rating.good, idempotency_key="dup", mode="learn"
        )
    populated.rollback()

    # The conflicting submission created no event for the second word.
    events = populated.scalars(select(ReviewEvent)).all()
    assert [e.word_id for e in events] == [words["abate"].id]


def test_reused_key_for_different_word_with_state_does_not_swap(populated: Session) -> None:
    """Regression: cross-word key reuse used to silently return the OTHER word's
    event with no scheduler change, dropping a genuine review."""
    words = words_by_slug(populated)
    svc = _service(populated)
    # Give the second word its own prior state so the replay path has a state
    # to (wrongly) return.
    svc.submit_review(
        word_id=words["cogent"].id, rating=Rating.good, idempotency_key="seed", mode="learn"
    )
    svc.submit_review(
        word_id=words["abate"].id, rating=Rating.good, idempotency_key="dup", mode="learn"
    )
    populated.commit()

    with pytest.raises(IdempotencyConflictError):
        svc.submit_review(
            word_id=words["cogent"].id, rating=Rating.again, idempotency_key="dup", mode="recall"
        )
    populated.rollback()


def test_unknown_word_raises(populated: Session) -> None:
    svc = _service(populated)
    with pytest.raises(WordNotFoundError):
        svc.submit_review(word_id=999999, rating=Rating.good, idempotency_key="x", mode="learn")


def test_unknown_session_id_raises_conflict(populated: Session) -> None:
    """Regression: a nonexistent session_id used to raise a raw FK
    IntegrityError (HTTP 500) instead of a handled domain error."""
    words = words_by_slug(populated)
    svc = _service(populated)
    with pytest.raises(SessionNotFoundError):
        svc.submit_review(
            word_id=words["abate"].id,
            rating=Rating.good,
            idempotency_key="s1",
            mode="learn",
            session_id=999999,
        )
    populated.rollback()
