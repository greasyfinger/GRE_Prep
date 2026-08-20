"""FSRS scheduler adapter tests with a frozen clock."""

from __future__ import annotations

import datetime as dt
import zoneinfo

import pytest
from app.learning.clock import FixedClock
from app.learning.models import CardState, Rating, SchedulerState
from app.learning.scheduler import FsrsSchedulerAdapter, algorithm_version

UTC = dt.UTC
T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _adapter(instant: dt.datetime = T0) -> FsrsSchedulerAdapter:
    return FsrsSchedulerAdapter(clock=FixedClock(instant))


@pytest.mark.parametrize("rating", [Rating.again, Rating.hard, Rating.good, Rating.easy])
def test_first_review_sets_a_future_due_and_records_algorithm(rating: Rating) -> None:
    adapter = _adapter()
    state = adapter.introduce(word_id=1, rating=rating)

    assert state.due is not None
    assert state.due > T0  # next review is scheduled in the future
    assert state.reps == 1
    assert state.algorithm == "fsrs"
    assert state.algorithm_version == algorithm_version()
    assert state.card_json  # serialized card persisted


def test_again_is_shorter_than_easy() -> None:
    again_state = _adapter().introduce(word_id=1, rating=Rating.again)
    easy_state = _adapter().introduce(word_id=2, rating=Rating.easy)
    assert again_state.due is not None and easy_state.due is not None
    # A failed first review comes back sooner than an easy one.
    assert (again_state.due - T0) < (easy_state.due - T0)


def test_rating_ordering_of_intervals_good_ge_hard() -> None:
    hard = _adapter().introduce(word_id=1, rating=Rating.hard)
    good = _adapter().introduce(word_id=2, rating=Rating.good)
    assert hard.due is not None and good.due is not None
    assert (good.due - T0) >= (hard.due - T0)


def test_incorrect_review_of_a_review_card_enters_relearning() -> None:
    adapter = _adapter()
    # Graduate the card to Review with successive Good ratings at due time.
    state = adapter.introduce(word_id=1, rating=Rating.good)
    for _ in range(3):
        assert state.due is not None
        adapter.review(state, Rating.good, reviewed_at=state.due)
    assert state.state == CardState.review.value

    # An "Again" (incorrect) on a Review card must enter relearning.
    lapses_before = state.lapses
    adapter.review(state, Rating.again, reviewed_at=state.due)
    assert state.state == CardState.relearning.value
    assert state.lapses == lapses_before + 1


def test_again_is_marked_incorrect_others_correct() -> None:
    adapter = _adapter()
    state = SchedulerState(word_id=1, state=CardState.new.value)
    again = adapter.review(state, Rating.again, reviewed_at=T0)
    assert again.is_correct is False
    good = adapter.review(state, Rating.good, reviewed_at=T0)
    assert good.is_correct is True


def test_timezone_of_review_instant_does_not_change_utc_due() -> None:
    """The same physical instant expressed in different zones yields the same
    UTC due instant."""
    ny = zoneinfo.ZoneInfo("America/New_York")
    instant_utc = dt.datetime(2026, 3, 10, 17, 0, tzinfo=UTC)
    instant_ny = instant_utc.astimezone(ny)  # same instant, different wall clock

    s_utc = FsrsSchedulerAdapter(clock=FixedClock(T0)).introduce(
        word_id=1, rating=Rating.good, reviewed_at=instant_utc
    )
    s_ny = FsrsSchedulerAdapter(clock=FixedClock(T0)).introduce(
        word_id=2, rating=Rating.good, reviewed_at=instant_ny
    )
    assert s_utc.due == s_ny.due
    assert s_utc.due is not None and s_utc.due.tzinfo is not None


def test_due_is_stored_as_utc_even_for_non_utc_input() -> None:
    tokyo = zoneinfo.ZoneInfo("Asia/Tokyo")
    instant = dt.datetime(2026, 1, 1, 9, 0, tzinfo=tokyo)
    state = FsrsSchedulerAdapter(clock=FixedClock(T0)).introduce(
        word_id=1, rating=Rating.good, reviewed_at=instant
    )
    assert state.due is not None
    assert state.due.utcoffset() == dt.timedelta(0)


def test_is_due_respects_clock() -> None:
    clock = FixedClock(T0)
    adapter = FsrsSchedulerAdapter(clock=clock)
    state = adapter.introduce(word_id=1, rating=Rating.good)
    assert state.due is not None
    assert adapter.is_due(state) is False  # scheduled in the future
    clock.set(state.due + dt.timedelta(seconds=1))
    assert adapter.is_due(state) is True


def test_new_card_roundtrips_through_json() -> None:
    adapter = _adapter()
    state = adapter.introduce(word_id=1, rating=Rating.good)
    # A second review reloads the card from JSON and continues consistently.
    first_due = state.due
    assert first_due is not None
    adapter.review(state, Rating.good, reviewed_at=first_due)
    assert state.due is not None and state.due > first_due
    assert state.reps == 2
