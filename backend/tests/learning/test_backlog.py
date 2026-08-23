"""Backlog feature tests: flag set/clear, section membership, queue exclusion.

Covers the Workstream A changes:

- ``SchedulerState.in_backlog`` is False by default and can be toggled.
- Section membership: to_learn / learned / backlog are mutually exclusive and
  exhaustive over all active words.
- The review queue EXCLUDES backlogged words.
- ``StudyService.move_to_backlog`` / ``return_to_learned`` are manual-only flag
  toggles: they do NOT apply an FSRS rating, they do NOT create a ReviewEvent
  or UnderstandingAttempt, and they only work for introduced words.
- Moving a never-introduced (or state==new) word to backlog raises
  ``WordNotIntroducedError``.
"""

from __future__ import annotations

import datetime as dt

import pytest
from app.learning.clock import FixedClock
from app.learning.models import CardState, Rating, ReviewEvent, SchedulerState, UnderstandingAttempt
from app.learning.piles import PileService, Section
from app.learning.queue import QueueService
from app.learning.service import (
    BacklogMoveResult,
    StudyService,
    WordNotIntroducedError,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .conftest import introduce, schedule, words_by_slug

UTC = dt.UTC
T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _svc(db: Session) -> StudyService:
    return StudyService(db, clock=FixedClock(T0))


def _pile_svc(db: Session) -> PileService:
    return PileService(db, clock=FixedClock(T0))


def _queue_svc(db: Session) -> QueueService:
    return QueueService(db, clock=FixedClock(T0))


# ---------------------------------------------------------------------------
# in_backlog flag: defaults and direct toggle
# ---------------------------------------------------------------------------


def test_in_backlog_defaults_to_false(populated: Session) -> None:
    """A freshly-introduced word has in_backlog == False."""
    words = words_by_slug(populated)
    state = introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    assert state.in_backlog is False


def test_in_backlog_can_be_set_and_cleared(populated: Session) -> None:
    """Setting and clearing in_backlog persists round-trip."""
    words = words_by_slug(populated)
    state = introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))

    state.in_backlog = True
    populated.commit()

    refreshed = populated.get(SchedulerState, state.id)
    assert refreshed is not None
    assert refreshed.in_backlog is True

    refreshed.in_backlog = False
    populated.commit()
    populated.refresh(refreshed)
    assert refreshed.in_backlog is False


# ---------------------------------------------------------------------------
# Section membership: to_learn / learned / backlog
# ---------------------------------------------------------------------------


def test_section_all_new_words_are_to_learn(populated: Session) -> None:
    """All active words start as to_learn when none are introduced."""
    svc = _pile_svc(populated)
    counts = svc.section_counts()
    assert counts.to_learn == 8
    assert counts.learned == 0
    assert counts.backlog == 0
    assert counts.total == 8


def test_section_introduced_word_lands_in_learned(populated: Session) -> None:
    """An introduced (non-backlogged) word moves from to_learn to learned."""
    words = words_by_slug(populated)
    introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))

    svc = _pile_svc(populated)
    counts = svc.section_counts()
    assert counts.to_learn == 7
    assert counts.learned == 1
    assert counts.backlog == 0


def test_section_backlogged_word_leaves_learned(populated: Session) -> None:
    """Setting in_backlog moves the word from learned to backlog."""
    words = words_by_slug(populated)
    state = introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    state.in_backlog = True
    populated.commit()

    svc = _pile_svc(populated)
    counts = svc.section_counts()
    assert counts.to_learn == 7
    assert counts.learned == 0
    assert counts.backlog == 1


def test_section_return_to_learned_moves_out_of_backlog(populated: Session) -> None:
    """Clearing in_backlog returns the word from backlog to learned."""
    words = words_by_slug(populated)
    state = introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    state.in_backlog = True
    populated.commit()

    state.in_backlog = False
    populated.commit()

    svc = _pile_svc(populated)
    counts = svc.section_counts()
    assert counts.learned == 1
    assert counts.backlog == 0


def test_sections_are_mutually_exclusive_and_exhaustive(populated: Session) -> None:
    """to_learn + learned + backlog == total active words at all times."""
    words = words_by_slug(populated)
    # Introduce some words with various states.
    introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    introduce(populated, words["cogent"], Rating.again, at=T0)
    st3 = introduce(populated, words["candor"], Rating.easy, at=T0 - dt.timedelta(days=1))
    st3.in_backlog = True
    populated.commit()

    svc = _pile_svc(populated)
    counts = svc.section_counts()
    assert counts.total == 8

    to_learn_ids = {w.id for w in svc.list_section(Section.to_learn)}
    learned_ids = {w.id for w in svc.list_section(Section.learned)}
    backlog_ids = {w.id for w in svc.list_section(Section.backlog)}

    # Mutually exclusive.
    assert not (to_learn_ids & learned_ids)
    assert not (learned_ids & backlog_ids)
    assert not (to_learn_ids & backlog_ids)

    # Exhaustive.
    assert len(to_learn_ids) + len(learned_ids) + len(backlog_ids) == 8

    # Specific membership.
    assert words["abate"].id in learned_ids
    assert words["cogent"].id in learned_ids
    assert words["candor"].id in backlog_ids

    # Counts match list lengths.
    assert counts.to_learn == len(to_learn_ids)
    assert counts.learned == len(learned_ids)
    assert counts.backlog == len(backlog_ids)


def test_section_counts_independent_of_list_limit(populated: Session) -> None:
    """Section counts are not affected by a display limit on list_section."""
    words = words_by_slug(populated)
    for slug in ("abate", "cogent", "candor", "prudent"):
        st = introduce(populated, words[slug], Rating.good, at=T0 - dt.timedelta(days=1))
        st.in_backlog = True
    populated.commit()

    svc = _pile_svc(populated)
    counts = svc.section_counts()
    assert counts.backlog == 4
    limited = svc.list_section(Section.backlog, limit=2)
    assert len(limited) == 2
    # Count is unaffected by the display limit.
    assert svc.section_counts().backlog == 4


# ---------------------------------------------------------------------------
# Queue exclusion of backlogged words
# ---------------------------------------------------------------------------


def test_queue_excludes_backlogged_word(populated: Session) -> None:
    """A backlogged word never appears in the review queue."""
    words = words_by_slug(populated)
    state = schedule(
        populated, words["abate"], state=CardState.review.value, due=T0 - dt.timedelta(days=1)
    )
    state.in_backlog = True
    populated.commit()

    queue = _queue_svc(populated).build_queue(new_limit=0)
    assert all(item.slug != "abate" for item in queue)


def test_queue_includes_non_backlogged_overdue_word(populated: Session) -> None:
    """An overdue word with in_backlog==False does appear in the queue."""
    words = words_by_slug(populated)
    schedule(populated, words["abate"], state=CardState.review.value, due=T0 - dt.timedelta(days=1))
    # abate.in_backlog is False by default (server_default / model default).

    queue = _queue_svc(populated).build_queue(new_limit=0)
    slugs = [item.slug for item in queue]
    assert "abate" in slugs


def test_queue_backlog_exclusion_does_not_affect_other_words(populated: Session) -> None:
    """Backlogging one word does not remove other due words from the queue."""
    words = words_by_slug(populated)
    st_abate = schedule(
        populated, words["abate"], state=CardState.review.value, due=T0 - dt.timedelta(days=1)
    )
    st_abate.in_backlog = True
    schedule(
        populated, words["cogent"], state=CardState.review.value, due=T0 - dt.timedelta(days=1)
    )
    populated.commit()

    queue = _queue_svc(populated).build_queue(new_limit=0)
    slugs = [item.slug for item in queue]
    assert "abate" not in slugs
    assert "cogent" in slugs


def test_return_from_backlog_restores_word_to_queue(populated: Session) -> None:
    """Clearing in_backlog makes the word eligible for the queue again."""
    words = words_by_slug(populated)
    state = schedule(
        populated, words["abate"], state=CardState.review.value, due=T0 - dt.timedelta(days=1)
    )
    state.in_backlog = True
    populated.commit()

    # While backlogged: not in queue.
    assert all(item.slug != "abate" for item in _queue_svc(populated).build_queue(new_limit=0))

    # After clearing: back in queue.
    state.in_backlog = False
    populated.commit()
    queue = _queue_svc(populated).build_queue(new_limit=0)
    assert any(item.slug == "abate" for item in queue)


# ---------------------------------------------------------------------------
# StudyService.move_to_backlog and return_to_learned
# ---------------------------------------------------------------------------


def test_move_to_backlog_sets_flag_without_fsrs_change(populated: Session) -> None:
    """move_to_backlog sets in_backlog=True; FSRS schedule is unchanged."""
    words = words_by_slug(populated)
    state = introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    due_before = state.due
    stability_before = state.stability
    reps_before = state.reps
    lapses_before = state.lapses

    svc = _svc(populated)
    result = svc.move_to_backlog(word_id=words["abate"].id)
    populated.commit()

    assert isinstance(result, BacklogMoveResult)
    assert result.direction == "to_backlog"
    assert result.state.in_backlog is True

    # FSRS fields untouched.
    populated.refresh(state)
    assert state.in_backlog is True
    assert state.due == due_before
    assert state.stability == stability_before
    assert state.reps == reps_before
    assert state.lapses == lapses_before

    # No ReviewEvent or UnderstandingAttempt created.
    assert populated.scalar(select(func.count()).select_from(ReviewEvent)) == 0
    assert populated.scalar(select(func.count()).select_from(UnderstandingAttempt)) == 0


def test_return_to_learned_clears_flag_without_fsrs_change(populated: Session) -> None:
    """return_to_learned clears in_backlog=False; FSRS schedule is unchanged."""
    words = words_by_slug(populated)
    state = introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    state.in_backlog = True
    populated.commit()

    due_before = state.due
    stability_before = state.stability

    svc = _svc(populated)
    result = svc.return_to_learned(word_id=words["abate"].id)
    populated.commit()

    assert isinstance(result, BacklogMoveResult)
    assert result.direction == "to_learned"
    assert result.state.in_backlog is False

    populated.refresh(state)
    assert state.in_backlog is False
    assert state.due == due_before
    assert state.stability == stability_before

    # No ReviewEvent or UnderstandingAttempt created.
    assert populated.scalar(select(func.count()).select_from(ReviewEvent)) == 0
    assert populated.scalar(select(func.count()).select_from(UnderstandingAttempt)) == 0


def test_move_to_backlog_is_idempotent(populated: Session) -> None:
    """Calling move_to_backlog twice is harmless."""
    words = words_by_slug(populated)
    introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))

    svc = _svc(populated)
    svc.move_to_backlog(word_id=words["abate"].id)
    populated.commit()
    svc.move_to_backlog(word_id=words["abate"].id)
    populated.commit()

    state = svc.get_state(words["abate"].id)
    assert state is not None
    assert state.in_backlog is True


def test_return_to_learned_is_idempotent(populated: Session) -> None:
    """Calling return_to_learned on a non-backlogged word is harmless."""
    words = words_by_slug(populated)
    introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))

    svc = _svc(populated)
    svc.return_to_learned(word_id=words["abate"].id)
    populated.commit()
    svc.return_to_learned(word_id=words["abate"].id)
    populated.commit()

    state = svc.get_state(words["abate"].id)
    assert state is not None
    assert state.in_backlog is False


def test_move_to_backlog_never_introduced_word_raises(populated: Session) -> None:
    """move_to_backlog rejects a word with no scheduler state."""
    words = words_by_slug(populated)
    svc = _svc(populated)
    with pytest.raises(WordNotIntroducedError):
        svc.move_to_backlog(word_id=words["abate"].id)
    populated.rollback()


def test_move_to_backlog_state_new_word_raises(populated: Session) -> None:
    """move_to_backlog rejects a word whose scheduler state is still 'new'."""
    words = words_by_slug(populated)
    populated.add(
        SchedulerState(word_id=words["abate"].id, state=CardState.new.value, reps=0, lapses=0)
    )
    populated.commit()
    svc = _svc(populated)
    with pytest.raises(WordNotIntroducedError):
        svc.move_to_backlog(word_id=words["abate"].id)
    populated.rollback()


def test_return_to_learned_never_introduced_word_raises(populated: Session) -> None:
    """return_to_learned rejects a word with no scheduler state."""
    words = words_by_slug(populated)
    svc = _svc(populated)
    with pytest.raises(WordNotIntroducedError):
        svc.return_to_learned(word_id=words["abate"].id)
    populated.rollback()


def test_move_to_backlog_removes_word_from_review_section(populated: Session) -> None:
    """After move_to_backlog, the word is in backlog section, not learned."""
    words = words_by_slug(populated)
    introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))

    svc_study = _svc(populated)
    svc_study.move_to_backlog(word_id=words["abate"].id)
    populated.commit()

    svc_pile = _pile_svc(populated)
    learned_ids = {w.id for w in svc_pile.list_section(Section.learned)}
    backlog_ids = {w.id for w in svc_pile.list_section(Section.backlog)}
    assert words["abate"].id not in learned_ids
    assert words["abate"].id in backlog_ids


def test_return_to_learned_removes_word_from_backlog_section(populated: Session) -> None:
    """After return_to_learned, the word is in learned section, not backlog."""
    words = words_by_slug(populated)
    state = introduce(populated, words["abate"], Rating.good, at=T0 - dt.timedelta(days=1))
    state.in_backlog = True
    populated.commit()

    svc_study = _svc(populated)
    svc_study.return_to_learned(word_id=words["abate"].id)
    populated.commit()

    svc_pile = _pile_svc(populated)
    learned_ids = {w.id for w in svc_pile.list_section(Section.learned)}
    backlog_ids = {w.id for w in svc_pile.list_section(Section.backlog)}
    assert words["abate"].id in learned_ids
    assert words["abate"].id not in backlog_ids
