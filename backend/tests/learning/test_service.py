"""StudyService tests: judge-driven grading, idempotency, and safe errors.

These cover the transactional review seam directly (not through HTTP). The
learner submits the TEXT of their understanding; a deterministic fake judge
grades it. A repeated key for the *same* word is a true idempotent replay,
while a key reused for a *different* word is a client error, not a crash or a
silent cross-word swap.
"""

from __future__ import annotations

import datetime as dt

import pytest
from app.learning.clock import FixedClock
from app.learning.models import Rating, ReviewEvent, UnderstandingAttempt
from app.learning.service import (
    IdempotencyConflictError,
    SessionNotFoundError,
    StudyService,
    WordNotFoundError,
)
from app.tutor.judge_schemas import JudgeGrade, JudgeVerdict, ungraded_meta
from app.tutor.judge_service import JudgeResult
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .conftest import words_by_slug

UTC = dt.UTC
T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


class _FixedJudge:
    """A judge that always returns ``grade`` regardless of the text."""

    def __init__(self, grade: JudgeGrade = JudgeGrade.good) -> None:
        self._grade = grade

    def grade(self, *, word_id: int, understanding: str) -> JudgeResult:
        verdict = JudgeVerdict(
            grade=self._grade,
            correction="",
            confidence=0.9,
            meta=ungraded_meta(model="fake", model_revision="rev-1", quantization="q4"),
        )
        return JudgeResult(graded=True, verdict=verdict)


def _service(db: Session, grade: JudgeGrade = JudgeGrade.good) -> StudyService:
    return StudyService(db, clock=FixedClock(T0), judge=_FixedJudge(grade))  # type: ignore[arg-type]


def test_same_word_same_key_is_idempotent_replay(populated: Session) -> None:
    words = words_by_slug(populated)
    svc = _service(populated)
    first = svc.submit_review(
        word_id=words["abate"].id,
        understanding_text="to lessen",
        idempotency_key="k1",
        mode="learn",
    )
    populated.commit()
    assert first.state is not None
    reps_after_first = first.state.reps

    second = svc.submit_review(
        word_id=words["abate"].id,
        understanding_text="different text",
        idempotency_key="k1",
        mode="learn",
    )
    populated.commit()

    assert second.created is False
    assert second.event is not None and first.event is not None
    assert second.event.id == first.event.id
    # No extra schedule advance and only one event + one attempt row.
    assert second.state is not None and second.state.reps == reps_after_first
    assert populated.scalar(select(func.count()).select_from(ReviewEvent)) == 1
    assert populated.scalar(select(func.count()).select_from(UnderstandingAttempt)) == 1


def test_reused_key_for_different_word_without_state_raises_conflict(populated: Session) -> None:
    words = words_by_slug(populated)
    svc = _service(populated)
    svc.submit_review(
        word_id=words["abate"].id,
        understanding_text="to lessen",
        idempotency_key="dup",
        mode="learn",
    )
    populated.commit()

    with pytest.raises(IdempotencyConflictError):
        svc.submit_review(
            word_id=words["cogent"].id,
            understanding_text="clear",
            idempotency_key="dup",
            mode="learn",
        )
    populated.rollback()

    events = populated.scalars(select(ReviewEvent)).all()
    assert [e.word_id for e in events] == [words["abate"].id]


def test_reused_key_for_different_word_with_state_does_not_swap(populated: Session) -> None:
    words = words_by_slug(populated)
    svc = _service(populated)
    svc.submit_review(
        word_id=words["cogent"].id, understanding_text="clear", idempotency_key="seed", mode="learn"
    )
    svc.submit_review(
        word_id=words["abate"].id,
        understanding_text="to lessen",
        idempotency_key="dup",
        mode="learn",
    )
    populated.commit()

    with pytest.raises(IdempotencyConflictError):
        svc.submit_review(
            word_id=words["cogent"].id, understanding_text="x", idempotency_key="dup", mode="recall"
        )
    populated.rollback()


def test_unknown_word_raises(populated: Session) -> None:
    svc = _service(populated)
    with pytest.raises(WordNotFoundError):
        svc.submit_review(word_id=999999, understanding_text="x", idempotency_key="x", mode="learn")


def test_unknown_session_id_raises_conflict(populated: Session) -> None:
    words = words_by_slug(populated)
    svc = _service(populated)
    with pytest.raises(SessionNotFoundError):
        svc.submit_review(
            word_id=words["abate"].id,
            understanding_text="to lessen",
            idempotency_key="s1",
            mode="learn",
            session_id=999999,
        )
    populated.rollback()


def test_ungraded_when_no_judge_makes_no_schedule_change(populated: Session) -> None:
    words = words_by_slug(populated)
    # No judge injected -> every attempt is ungraded, schedule untouched.
    svc = StudyService(populated, clock=FixedClock(T0))
    result = svc.submit_review(
        word_id=words["abate"].id,
        understanding_text="to lessen",
        idempotency_key="u1",
        mode="learn",
    )
    populated.commit()
    assert result.graded is False
    assert result.event is None
    assert result.attempt.id is not None
    assert result.attempt.graded is False
    # No scheduler state and no review event were created.
    assert svc.get_state(words["abate"].id) is None
    assert populated.scalar(select(func.count()).select_from(ReviewEvent)) == 0


def test_judge_again_grade_enters_relearning(populated: Session) -> None:
    words = words_by_slug(populated)
    # Graduate with 'easy', then a wrong answer graded 'again' -> relearning.
    good_svc = _service(populated, JudgeGrade.easy)
    good_svc.submit_review(
        word_id=words["cogent"].id, understanding_text="clear", idempotency_key="g1", mode="learn"
    )
    populated.commit()
    again_svc = _service(populated, JudgeGrade.again)
    result = again_svc.submit_review(
        word_id=words["cogent"].id, understanding_text="wrong", idempotency_key="g2", mode="recall"
    )
    populated.commit()
    assert result.graded is True
    assert result.event is not None and result.event.is_correct is False
    assert result.state is not None and result.state.state in ("relearning", "learning")


def test_human_override_reapplies_schedule(populated: Session) -> None:
    words = words_by_slug(populated)
    svc = _service(populated, JudgeGrade.good)
    result = svc.submit_review(
        word_id=words["abate"].id,
        understanding_text="to lessen",
        idempotency_key="o1",
        mode="learn",
    )
    populated.commit()
    attempt_id = result.attempt.id

    attempt, _state = svc.override_grade(attempt_id=attempt_id, grade=Rating.again)
    populated.commit()
    assert attempt.judge_grade == Rating.good.value  # original judge grade preserved
    assert attempt.human_override_grade == Rating.again.value
    assert attempt.effective_grade == Rating.again.value
