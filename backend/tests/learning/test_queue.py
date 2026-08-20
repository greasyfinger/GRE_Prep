"""Daily queue ordering tests: tier priority and new-limit behavior.

Uses explicit ``schedule()`` placement so ordering assertions do not depend on
FSRS interval lengths.
"""

from __future__ import annotations

import datetime as dt

from app.learning.clock import FixedClock
from app.learning.models import CardState
from app.learning.queue import QueueReason, QueueService
from sqlalchemy.orm import Session

from .conftest import schedule, words_by_slug

UTC = dt.UTC
T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def test_only_new_when_nothing_introduced(populated: Session) -> None:
    svc = QueueService(populated, clock=FixedClock(T0))
    queue = svc.build_queue(new_limit=3)
    assert len(queue) == 3
    assert all(item.reason is QueueReason.new for item in queue)


def test_new_limit_bounds_only_the_new_slice(populated: Session) -> None:
    svc = QueueService(populated, clock=FixedClock(T0))
    assert len(svc.build_queue(new_limit=0)) == 0
    assert len(svc.build_queue(new_limit=5)) == 5
    # Never exceeds the number of available new words (8).
    assert len(svc.build_queue(new_limit=100)) == 8


def test_learning_and_overdue_precede_due_today_and_new(populated: Session) -> None:
    words = words_by_slug(populated)
    # A learning item due now.
    schedule(populated, words["cogent"], state=CardState.learning.value, due=T0)
    # An overdue review item.
    schedule(populated, words["abate"], state=CardState.review.value, due=T0 - dt.timedelta(days=3))
    # A review item due exactly now.
    schedule(populated, words["candor"], state=CardState.review.value, due=T0)

    svc = QueueService(populated, clock=FixedClock(T0))
    queue = svc.build_queue(new_limit=2)
    reasons = [item.reason for item in queue]

    first_new = next(i for i, r in enumerate(reasons) if r is QueueReason.new)
    assert all(r is not QueueReason.new for r in reasons[:first_new])

    order = [r for r in reasons if r is not QueueReason.new]
    rank = {QueueReason.learning: 0, QueueReason.overdue: 1, QueueReason.due_today: 2}
    assert order == sorted(order, key=lambda r: rank[r])
    assert order[0] is QueueReason.learning
    assert QueueReason.overdue in order
    assert QueueReason.due_today in order


def test_most_overdue_first_within_overdue_tier(populated: Session) -> None:
    words = words_by_slug(populated)
    schedule(
        populated, words["abate"], state=CardState.review.value, due=T0 - dt.timedelta(days=20)
    )
    schedule(
        populated, words["cogent"], state=CardState.review.value, due=T0 - dt.timedelta(days=2)
    )

    svc = QueueService(populated, clock=FixedClock(T0))
    overdue = [i for i in svc.build_queue(new_limit=0) if i.reason is QueueReason.overdue]
    assert [i.slug for i in overdue] == ["abate", "cogent"]  # most overdue first


def test_due_work_never_dropped_regardless_of_new_limit(populated: Session) -> None:
    words = words_by_slug(populated)
    for slug in ("abate", "cogent", "candor"):
        schedule(
            populated, words[slug], state=CardState.review.value, due=T0 - dt.timedelta(days=1)
        )

    svc = QueueService(populated, clock=FixedClock(T0))
    queue = svc.build_queue(new_limit=0)
    overdue = [i for i in queue if i.reason is QueueReason.overdue]
    assert len(overdue) == 3


def test_next_item_prefers_learning(populated: Session) -> None:
    words = words_by_slug(populated)
    schedule(populated, words["quell"], state=CardState.learning.value, due=T0)
    schedule(populated, words["abate"], state=CardState.review.value, due=T0 - dt.timedelta(days=1))
    svc = QueueService(populated, clock=FixedClock(T0))
    nxt = svc.next_item(new_limit=5)
    assert nxt is not None
    assert nxt.reason is QueueReason.learning
    assert nxt.slug == "quell"


def test_introduced_word_not_double_counted_as_new(populated: Session) -> None:
    words = words_by_slug(populated)
    schedule(populated, words["abate"], state=CardState.learning.value, due=T0)
    svc = QueueService(populated, clock=FixedClock(T0))
    queue = svc.build_queue(new_limit=100)
    slugs = [i.slug for i in queue]
    assert slugs.count("abate") == 1
    abate = next(i for i in queue if i.slug == "abate")
    assert abate.reason is QueueReason.learning


def test_future_review_not_in_queue(populated: Session) -> None:
    words = words_by_slug(populated)
    schedule(populated, words["abate"], state=CardState.review.value, due=T0 + dt.timedelta(days=5))
    svc = QueueService(populated, clock=FixedClock(T0))
    queue = svc.build_queue(new_limit=0)
    assert all(i.slug != "abate" for i in queue)  # not yet due
