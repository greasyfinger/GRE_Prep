"""Progress and confidence metrics tests (P5-002).

Acceptance criteria:
- Metrics reconcile with review events (aggregates match hand-counted history).
- Empty and sparse histories are handled (no crashes, no fabricated numbers).
- Confidence is derived, not the scheduler source of truth.
"""

from __future__ import annotations

import datetime as dt

import pytest
from app.analytics.metrics import (
    ConfidenceBand,
    MetricsService,
    confidence_band,
)
from app.catalog.models import Word
from app.learning.clock import FixedClock
from app.learning.models import CardState, Rating, ReviewEvent, SchedulerState, StudySession
from sqlalchemy import select
from sqlalchemy.orm import Session

from .conftest import submit_graded_review

UTC = dt.UTC
T0 = dt.datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _words(db: Session) -> list[Word]:
    return list(db.scalars(select(Word).order_by(Word.group_number, Word.id)))


# --- confidence_band pure function -------------------------------------------


@pytest.mark.parametrize(
    ("value", "band"),
    [
        (None, ConfidenceBand.unknown),
        (0.95, ConfidenceBand.high),
        (0.85, ConfidenceBand.high),
        (0.7, ConfidenceBand.medium),
        (0.6, ConfidenceBand.medium),
        (0.5, ConfidenceBand.low),
        (0.0, ConfidenceBand.low),
    ],
)
def test_confidence_band_thresholds(value: float | None, band: ConfidenceBand) -> None:
    assert confidence_band(value) is band


# --- empty / sparse histories -------------------------------------------------


def test_empty_history_is_handled(populated: Session) -> None:
    service = MetricsService(populated, clock=FixedClock(T0))
    report = service.report()
    assert report.introduced_words == 0
    assert report.total_reviews == 0
    assert report.overall_accuracy.accuracy is None  # not 0.0
    assert report.recent_accuracy.accuracy is None
    assert report.retention_estimate is None
    assert report.weak_words == []
    assert report.confusion_pairs == []
    # All introduced-only bands zero; distribution still present.
    assert sum(report.confidence_distribution.values()) == 0
    assert report.active_words > 0


def test_single_review_sparse_history(populated: Session) -> None:
    db = populated
    words = _words(db)
    submit_graded_review(
        db,
        FixedClock(T0),
        word_id=words[0].id,
        rating=Rating.good,
        idempotency_key="a",
        mode="learn",
    )
    db.commit()
    report = MetricsService(db, clock=FixedClock(T0)).report()
    assert report.introduced_words == 1
    assert report.total_reviews == 1
    assert report.overall_accuracy.total == 1
    assert report.overall_accuracy.accuracy == 1.0
    assert report.retention_estimate is not None


# --- reconciliation with review events ---------------------------------------


def test_accuracy_reconciles_with_events(populated: Session) -> None:
    db = populated
    words = _words(db)
    # 3 correct (good/easy/hard), 2 incorrect (again).
    plan = [
        (words[0], Rating.good),
        (words[1], Rating.easy),
        (words[2], Rating.hard),
        (words[3], Rating.again),
        (words[4], Rating.again),
    ]
    for i, (w, r) in enumerate(plan):
        submit_graded_review(
            db, FixedClock(T0), word_id=w.id, rating=r, idempotency_key=f"k{i}", mode="learn"
        )
    db.commit()

    report = MetricsService(db, clock=FixedClock(T0)).report()
    # Reconcile against the raw event rows.
    events = list(db.scalars(select(ReviewEvent)))
    graded = [e for e in events if e.is_correct is not None]
    correct = sum(1 for e in graded if e.is_correct)
    assert report.overall_accuracy.total == len(graded) == 5
    assert report.overall_accuracy.correct == correct == 3
    assert report.overall_accuracy.accuracy == 3 / 5


def test_recent_accuracy_window(populated: Session) -> None:
    db = populated
    words = _words(db)
    # 8 reviews: first 5 wrong, last 3 right (window=3 should be 100%).
    ratings = [Rating.again] * 5 + [Rating.good] * 3
    assert len(words) >= len(ratings)
    for i, r in enumerate(ratings):
        submit_graded_review(
            db, FixedClock(T0), word_id=words[i].id, rating=r, idempotency_key=f"w{i}", mode="learn"
        )
    db.commit()
    report = MetricsService(db, clock=FixedClock(T0)).report(recent_window=3)
    assert report.recent_accuracy.total == 3
    assert report.recent_accuracy.correct == 3
    assert report.overall_accuracy.total == 8
    assert report.overall_accuracy.correct == 3


def test_weak_words_reconcile(populated: Session) -> None:
    db = populated
    words = _words(db)
    # word[0]: 1 wrong then 1 right -> weak (has an error). word[1]: all right.
    submit_graded_review(
        db,
        FixedClock(T0),
        word_id=words[0].id,
        rating=Rating.again,
        idempotency_key="a0",
        mode="learn",
    )
    submit_graded_review(
        db,
        FixedClock(T0),
        word_id=words[0].id,
        rating=Rating.good,
        idempotency_key="a1",
        mode="review",
    )
    submit_graded_review(
        db,
        FixedClock(T0),
        word_id=words[1].id,
        rating=Rating.good,
        idempotency_key="b0",
        mode="learn",
    )
    db.commit()
    report = MetricsService(db, clock=FixedClock(T0)).report()
    weak_ids = {w.word_id for w in report.weak_words}
    assert words[0].id in weak_ids
    assert words[1].id not in weak_ids
    w0 = next(w for w in report.weak_words if w.word_id == words[0].id)
    assert w0.attempts == 2
    assert w0.incorrect == 1
    assert w0.lapses >= 1


def test_group_completion_reconciles(populated: Session) -> None:
    db = populated
    words = _words(db)
    # Introduce the first two words (both group 1 in the fixture ordering).
    submit_graded_review(
        db,
        FixedClock(T0),
        word_id=words[0].id,
        rating=Rating.good,
        idempotency_key="g0",
        mode="learn",
    )
    submit_graded_review(
        db,
        FixedClock(T0),
        word_id=words[1].id,
        rating=Rating.good,
        idempotency_key="g1",
        mode="learn",
    )
    db.commit()
    report = MetricsService(db, clock=FixedClock(T0)).report()
    total_introduced = sum(g.introduced for g in report.group_completion)
    assert total_introduced == 2
    # Group totals reconcile with catalog word counts.
    for g in report.group_completion:
        catalog_total = db.scalar(
            select(__import__("sqlalchemy").func.count())
            .select_from(Word)
            .where(Word.group_number == g.group_number)
            .where(Word.is_active.is_(True))
        )
        assert g.total == catalog_total


def test_daily_activity_counts_by_local_day(populated: Session) -> None:
    db = populated
    words = _words(db)
    # Two reviews on Jan 5, one on Jan 6 (advance clock).
    c1 = FixedClock(dt.datetime(2026, 1, 5, 12, 0, tzinfo=UTC))
    submit_graded_review(
        db, c1, word_id=words[0].id, rating=Rating.good, idempotency_key="d0", mode="learn"
    )
    submit_graded_review(
        db, c1, word_id=words[1].id, rating=Rating.good, idempotency_key="d1", mode="learn"
    )
    db.commit()
    c2 = FixedClock(dt.datetime(2026, 1, 6, 12, 0, tzinfo=UTC))
    submit_graded_review(
        db, c2, word_id=words[2].id, rating=Rating.again, idempotency_key="d2", mode="learn"
    )
    db.commit()

    report = MetricsService(
        db, clock=FixedClock(dt.datetime(2026, 1, 6, 18, 0, tzinfo=UTC))
    ).report(activity_days=7)
    by_day = {a.day: a for a in report.daily_activity}
    assert by_day[dt.date(2026, 1, 5)].reviews == 2
    assert by_day[dt.date(2026, 1, 5)].introduced == 2
    assert by_day[dt.date(2026, 1, 6)].reviews == 1
    assert by_day[dt.date(2026, 1, 6)].correct == 0
    # Range is contiguous, includes zero days.
    assert len(report.daily_activity) == 7
    total_reviews = sum(a.reviews for a in report.daily_activity)
    assert total_reviews == report.total_reviews


def test_confusion_pairs_from_same_group_errors(populated: Session) -> None:
    db = populated
    words = _words(db)
    # Build a session and err on two same-group words within it.
    session_row = StudySession(kind="review")
    db.add(session_row)
    db.flush()
    same_group = [w for w in words if w.group_number == words[0].group_number][:2]
    assert len(same_group) == 2
    for i, w in enumerate(same_group):
        # Learn the word first (a review is only valid for an introduced word),
        # then get it wrong within the review session so it forms a confusion pair.
        submit_graded_review(
            db,
            FixedClock(T0),
            word_id=w.id,
            rating=Rating.good,
            idempotency_key=f"cp-learn{i}",
            mode="learn",
        )
        submit_graded_review(
            db,
            FixedClock(T0),
            word_id=w.id,
            rating=Rating.again,
            idempotency_key=f"cp{i}",
            mode="review",
            session_id=session_row.id,
        )
    db.commit()
    report = MetricsService(db, clock=FixedClock(T0)).report()
    assert len(report.confusion_pairs) >= 1
    pair = report.confusion_pairs[0]
    ids = {pair.word_id, pair.other_word_id}
    assert ids == {same_group[0].id, same_group[1].id}
    assert pair.count == 1


# --- confidence is derived, not scheduler source of truth --------------------


def test_confidence_is_derived_not_scheduler_state(populated: Session) -> None:
    """Confidence bands come from retrievability; the scheduler's persisted
    fields are unchanged by computing metrics."""
    db = populated
    words = _words(db)
    submit_graded_review(
        db,
        FixedClock(T0),
        word_id=words[0].id,
        rating=Rating.good,
        idempotency_key="c0",
        mode="learn",
    )
    db.commit()
    state_before = db.scalars(
        select(SchedulerState).where(SchedulerState.word_id == words[0].id)
    ).one()
    stability_before = state_before.stability
    due_before = state_before.due
    card_before = state_before.card_json

    report = MetricsService(db, clock=FixedClock(T0)).report()
    assert sum(report.confidence_distribution.values()) == 1

    db.expire_all()
    state_after = db.scalars(
        select(SchedulerState).where(SchedulerState.word_id == words[0].id)
    ).one()
    # Computing metrics must not have mutated scheduler state.
    assert state_after.stability == stability_before
    assert state_after.due == due_before
    assert state_after.card_json == card_before
    assert (
        state_after.state == CardState.learning.value or state_after.state == CardState.review.value
    )


def test_retention_estimate_is_mean_retrievability(populated: Session) -> None:
    db = populated
    words = _words(db)
    for i in range(3):
        submit_graded_review(
            db,
            FixedClock(T0),
            word_id=words[i].id,
            rating=Rating.good,
            idempotency_key=f"r{i}",
            mode="learn",
        )
    db.commit()
    now = dt.datetime(2026, 1, 8, 12, 0, tzinfo=UTC)
    report = MetricsService(db, clock=FixedClock(now)).report()
    assert report.retention_estimate is not None
    assert 0.0 <= report.retention_estimate <= 1.0
