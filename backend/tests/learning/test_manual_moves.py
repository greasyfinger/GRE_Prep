"""Tests for learner-initiated schedule changes (skip + manual pile moves).

These cover the non-judge paths added for the review UX:

- ``skip_review``: a self-declared blank applies the lowest FSRS rating (Again)
  through the adapter, works with no judge (offline), and is idempotent.
- ``manual_move``: promote (Revision -> Done, Good) and demote (Done ->
  Revision, Again) apply real FSRS ratings; piles stay derived from state.
- Both refuse a never-introduced word: FSRS ratings are recall grades and a
  word with no recall to grade must go through Learn first.
- A ``recall`` review of a never-introduced word is likewise rejected.
"""

from __future__ import annotations

import datetime as dt

import pytest
from app.learning.clock import FixedClock
from app.learning.models import (
    CardState,
    Rating,
    ReviewEvent,
    SchedulerState,
    UnderstandingAttempt,
)
from app.learning.piles import Pile, PileService
from app.learning.service import (
    MODE_MANUAL_DEMOTE,
    MODE_MANUAL_PROMOTE,
    MODE_SKIP,
    StudyService,
    WordNotIntroducedError,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .conftest import introduce, schedule, words_by_slug

UTC = dt.UTC
T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _service(db: Session) -> StudyService:
    # No judge: proves skip/manual moves never touch the judge (work offline).
    return StudyService(db, clock=FixedClock(T0))


# --- skip_review -------------------------------------------------------------


def test_skip_applies_again_without_a_judge(populated: Session) -> None:
    words = words_by_slug(populated)
    # A learned card sitting in review, due now.
    introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    svc = _service(populated)

    result = svc.skip_review(word_id=words["abate"].id, idempotency_key="s1")
    populated.commit()

    assert result.graded is False  # no judge produced this
    assert result.event is not None
    assert result.event.mode == MODE_SKIP
    assert result.event.rating == Rating.again.value
    assert result.event.is_correct is False
    assert result.attempt.skipped is True
    # The attempt records the applied rating but is not a judge grade.
    assert result.attempt.judge_grade == Rating.again.value
    assert result.attempt.graded is False


def test_skip_is_idempotent(populated: Session) -> None:
    words = words_by_slug(populated)
    introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    svc = _service(populated)
    first = svc.skip_review(word_id=words["abate"].id, idempotency_key="dup")
    populated.commit()
    second = svc.skip_review(word_id=words["abate"].id, idempotency_key="dup")
    populated.commit()

    assert second.created is False
    assert first.event is not None and second.event is not None
    assert second.event.id == first.event.id
    assert populated.scalar(select(func.count()).select_from(ReviewEvent)) == 1
    assert populated.scalar(select(func.count()).select_from(UnderstandingAttempt)) == 1


def test_skip_never_introduced_word_raises(populated: Session) -> None:
    words = words_by_slug(populated)  # no scheduler state at all
    svc = _service(populated)
    with pytest.raises(WordNotIntroducedError):
        svc.skip_review(word_id=words["abate"].id, idempotency_key="s2")
    populated.rollback()
    assert populated.scalar(select(func.count()).select_from(ReviewEvent)) == 0


# --- manual_move -------------------------------------------------------------


def test_promote_marks_learned_and_lands_in_done(populated: Session) -> None:
    words = words_by_slug(populated)
    # A genuinely learned card (real FSRS state) that is currently overdue, so
    # it sits in Revision. Introduced with Easy well in the past -> review state.
    introduce(populated, words["cogent"], Rating.easy, at=T0 - dt.timedelta(days=20))
    piles_before = PileService(populated, clock=FixedClock(T0))
    assert words["cogent"].id in {w.id for w in piles_before.list_pile(Pile.revision)}
    svc = _service(populated)

    result = svc.manual_move(
        word_id=words["cogent"].id, direction="promote", idempotency_key="m1"
    )
    populated.commit()

    assert result.event is not None
    assert result.event.mode == MODE_MANUAL_PROMOTE
    assert result.event.rating == Rating.good.value
    # Good pushes the due date out, so it derives into Done, not Revision.
    piles = PileService(populated, clock=FixedClock(T0))
    done_ids = {w.id for w in piles.list_pile(Pile.done)}
    revision_ids = {w.id for w in piles.list_pile(Pile.revision)}
    assert words["cogent"].id in done_ids
    assert words["cogent"].id not in revision_ids


def test_demote_moves_out_of_learned_into_revision(populated: Session) -> None:
    words = words_by_slug(populated)
    # A learned card, not due (would sit in Done).
    schedule(
        populated,
        words["abate"],
        state=CardState.review.value,
        due=T0 + dt.timedelta(days=30),
    )
    svc = _service(populated)

    result = svc.manual_move(
        word_id=words["abate"].id, direction="demote", idempotency_key="m2"
    )
    populated.commit()

    assert result.event is not None
    assert result.event.mode == MODE_MANUAL_DEMOTE
    assert result.event.rating == Rating.again.value
    # Again makes it due/relearning, so it derives into Revision, out of Done.
    piles = PileService(populated, clock=FixedClock(T0))
    revision_ids = {w.id for w in piles.list_pile(Pile.revision)}
    done_ids = {w.id for w in piles.list_pile(Pile.done)}
    assert words["abate"].id in revision_ids
    assert words["abate"].id not in done_ids


def test_manual_move_never_introduced_word_raises(populated: Session) -> None:
    words = words_by_slug(populated)  # no state
    svc = _service(populated)
    with pytest.raises(WordNotIntroducedError):
        svc.manual_move(word_id=words["abate"].id, direction="promote", idempotency_key="m3")
    populated.rollback()
    # A state row that is still 'new' is also not introduced.
    populated.add(
        SchedulerState(word_id=words["abate"].id, state=CardState.new.value, reps=0, lapses=0)
    )
    populated.commit()
    with pytest.raises(WordNotIntroducedError):
        svc.manual_move(word_id=words["abate"].id, direction="demote", idempotency_key="m4")
    populated.rollback()


def test_manual_move_bad_direction_raises(populated: Session) -> None:
    words = words_by_slug(populated)
    schedule(populated, words["abate"], state=CardState.review.value, due=T0)
    svc = _service(populated)
    with pytest.raises(ValueError):
        svc.manual_move(word_id=words["abate"].id, direction="sideways", idempotency_key="m5")


# --- review of a never-introduced word --------------------------------------


def test_recall_review_of_never_introduced_word_raises(populated: Session) -> None:
    words = words_by_slug(populated)
    svc = _service(populated)
    with pytest.raises(WordNotIntroducedError):
        svc.submit_review(
            word_id=words["abate"].id,
            understanding_text="something",
            idempotency_key="r1",
            mode="recall",
        )
    populated.rollback()
    assert populated.scalar(select(func.count()).select_from(ReviewEvent)) == 0
