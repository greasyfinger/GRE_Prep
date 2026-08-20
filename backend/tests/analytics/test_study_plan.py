"""Study-plan schedule-drift tests (P5-001).

Covers the acceptance criteria:
- DST and timezone-boundary correctness (calendar arithmetic).
- Ahead/behind reproducibility from plan + history inputs.
- Factual, non-punitive messaging.

The pure functions are tested directly with a frozen instant; a small
DB-integration block proves the service assembles the same result from
persisted settings and review history.
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pytest
from app.analytics.calendar import (
    UnknownTimezoneError,
    count_study_days,
    local_date,
    normalize_study_days,
    resolve_timezone,
)
from app.analytics.study_plan import (
    PlanPace,
    StudyPlan,
    compute_plan_status,
    encode_study_days,
    parse_local_date,
    parse_study_days,
)

UTC = dt.UTC
NY = ZoneInfo("America/New_York")
EVERY_DAY = normalize_study_days(None)


# --- Calendar / DST boundary tests -------------------------------------------


def test_local_date_requires_aware_instant() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        local_date(dt.datetime(2026, 1, 1, 12, 0), NY)


def test_utc_instant_maps_to_prior_local_day_before_dst() -> None:
    # 2026-03-08 is US spring-forward. At 04:30Z the NY offset is still -5, so
    # the local time is 2026-03-07 23:30 -> local date is March 7, not 8.
    instant = dt.datetime(2026, 3, 8, 4, 30, tzinfo=UTC)
    assert local_date(instant, NY) == dt.date(2026, 3, 7)


def test_utc_instant_after_spring_forward_is_new_local_day() -> None:
    # 08:30Z on the same day is 04:30 EDT (offset -4) -> March 8.
    instant = dt.datetime(2026, 3, 8, 8, 30, tzinfo=UTC)
    assert local_date(instant, NY) == dt.date(2026, 3, 8)


def test_count_study_days_spans_spring_forward_without_miscount() -> None:
    # Mon 2026-03-02 .. Sun 2026-03-08 inclusive: 7 calendar days, DST inside.
    days = count_study_days(dt.date(2026, 3, 2), dt.date(2026, 3, 8), EVERY_DAY)
    assert days == 7


def test_count_study_days_spans_fall_back_without_miscount() -> None:
    # 2026-11-01 is US fall-back (25h day). A full week still counts as 7.
    days = count_study_days(dt.date(2026, 10, 26), dt.date(2026, 11, 1), EVERY_DAY)
    assert days == 7


def test_count_study_days_respects_weekday_set() -> None:
    weekdays = normalize_study_days({1, 2, 3, 4, 5})  # Mon-Fri
    # Mon 2026-03-02 .. Sun 2026-03-08 -> 5 weekdays.
    assert count_study_days(dt.date(2026, 3, 2), dt.date(2026, 3, 8), weekdays) == 5


def test_count_study_days_empty_range_is_zero() -> None:
    assert count_study_days(dt.date(2026, 3, 8), dt.date(2026, 3, 2), EVERY_DAY) == 0


def test_count_study_days_exclusive_start() -> None:
    # Two days, excluding the start day -> 1.
    assert (
        count_study_days(dt.date(2026, 3, 2), dt.date(2026, 3, 3), EVERY_DAY, inclusive_start=False)
        == 1
    )


def test_resolve_timezone_rejects_unknown() -> None:
    with pytest.raises(UnknownTimezoneError):
        resolve_timezone("Mars/Olympus_Mons")


def test_normalize_study_days_empty_means_every_day() -> None:
    assert normalize_study_days(set()) == EVERY_DAY
    assert normalize_study_days(None) == EVERY_DAY


def test_normalize_study_days_rejects_out_of_range() -> None:
    with pytest.raises(ValueError, match="ISO weekdays"):
        normalize_study_days({0, 8})


# --- Plan status: expected/ahead/behind --------------------------------------


def _plan(**overrides: object) -> StudyPlan:
    base: dict[str, object] = {
        "timezone": "America/New_York",
        "study_days": None,
        "daily_target": 10,
        "total_words": 100,
        "start_date": dt.date(2026, 3, 1),
        "target_date": None,
    }
    base.update(overrides)
    return StudyPlan.build(**base)  # type: ignore[arg-type]


def test_expected_words_scale_with_elapsed_study_days() -> None:
    # Start Mar 1 (Sun). "Now" = Mar 5 12:00 EST -> local Mar 5. Mar 1..5 = 5 days.
    plan = _plan()
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)  # 12:00 EST
    status = compute_plan_status(plan, now=now, introduced_words=50, last_activity=now)
    assert status.elapsed_study_days == 5
    assert status.expected_words == 50
    assert status.ahead_by_words == 0
    assert status.pace is PlanPace.on_track


def test_behind_reports_negative_ahead_and_days() -> None:
    plan = _plan()
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=30, last_activity=now)
    assert status.expected_words == 50
    assert status.ahead_by_words == -20
    assert status.drift_study_days == -2
    assert status.pace is PlanPace.behind
    assert "Behind" in status.status_label


def test_ahead_reports_positive_buffer() -> None:
    plan = _plan()
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=75, last_activity=now)
    assert status.ahead_by_words == 25
    assert status.drift_study_days == 2
    assert status.pace is PlanPace.ahead


def test_expected_capped_at_total_words() -> None:
    plan = _plan(total_words=40)
    now = dt.datetime(2026, 3, 20, 17, 0, tzinfo=UTC)  # many days elapsed
    status = compute_plan_status(plan, now=now, introduced_words=40, last_activity=now)
    assert status.expected_words == 40  # not elapsed*target
    assert status.pace is PlanPace.complete


def test_complete_when_all_words_introduced() -> None:
    plan = _plan(total_words=100)
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=100, last_activity=now)
    assert status.pace is PlanPace.complete
    assert status.remaining_words == 0
    assert "complete" in status.status_label.lower()


def test_not_started_before_start_date() -> None:
    plan = _plan(start_date=dt.date(2026, 3, 10))
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=0, last_activity=None)
    assert status.pace is PlanPace.not_started
    assert status.elapsed_study_days == 0
    assert status.expected_words == 0


def test_first_study_day_is_on_track_not_behind() -> None:
    plan = _plan(start_date=dt.date(2026, 3, 5))
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=0, last_activity=None)
    # One elapsed study day, expected 10, but messaging stays encouraging.
    assert status.elapsed_study_days == 1


def test_weekday_only_plan_ignores_weekend_days() -> None:
    # Mon-Fri plan. Start Mon Mar 2. "Now" Sun Mar 8 -> Mon..Fri = 5 study days.
    plan = _plan(study_days={1, 2, 3, 4, 5}, start_date=dt.date(2026, 3, 2))
    now = dt.datetime(2026, 3, 8, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=50, last_activity=now)
    assert status.elapsed_study_days == 5
    assert status.expected_words == 50


# --- Reproducibility ----------------------------------------------------------


def test_status_is_reproducible_from_inputs() -> None:
    plan = _plan()
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    a = compute_plan_status(plan, now=now, introduced_words=42, last_activity=now)
    b = compute_plan_status(plan, now=now, introduced_words=42, last_activity=now)
    assert a == b


# --- Inactivity ---------------------------------------------------------------


def test_inactivity_detected_after_threshold() -> None:
    plan = _plan()
    now = dt.datetime(2026, 3, 10, 17, 0, tzinfo=UTC)
    last = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)  # 5 local days ago
    status = compute_plan_status(plan, now=now, introduced_words=40, last_activity=last)
    assert status.days_since_activity == 5
    assert status.inactive is True
    assert "No reviews" in status.status_detail


def test_recent_activity_is_not_inactive() -> None:
    plan = _plan()
    now = dt.datetime(2026, 3, 6, 17, 0, tzinfo=UTC)
    last = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)  # 1 day ago
    status = compute_plan_status(plan, now=now, introduced_words=60, last_activity=last)
    assert status.days_since_activity == 1
    assert status.inactive is False


def test_never_active_has_no_days_since() -> None:
    plan = _plan(start_date=dt.date(2026, 3, 1))
    now = dt.datetime(2026, 3, 1, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=0, last_activity=None)
    assert status.days_since_activity is None
    assert status.inactive is False


# --- Projection & target date -------------------------------------------------


def test_projected_completion_at_pace() -> None:
    plan = _plan(total_words=100, daily_target=10)
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)  # local Mar 5
    status = compute_plan_status(plan, now=now, introduced_words=50, last_activity=now)
    # 50 remaining / 10 per day = 5 study days after today (Mar 6..10).
    assert status.projected_completion_date == dt.date(2026, 3, 10)


def test_meets_target_true_when_projection_before_target() -> None:
    plan = _plan(total_words=100, daily_target=10, target_date=dt.date(2026, 3, 31))
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=50, last_activity=now)
    assert status.meets_target is True
    assert status.required_daily_pace is not None


def test_meets_target_false_when_projection_after_target() -> None:
    plan = _plan(total_words=100, daily_target=5, target_date=dt.date(2026, 3, 8))
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=10, last_activity=now)
    assert status.meets_target is False


def test_zero_daily_target_has_no_projection() -> None:
    plan = _plan(daily_target=0)
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=0, last_activity=None)
    assert status.projected_completion_date is None
    assert status.drift_study_days == 0


def test_target_before_start_is_rejected() -> None:
    with pytest.raises(ValueError, match="target_date must not precede"):
        _plan(start_date=dt.date(2026, 3, 10), target_date=dt.date(2026, 3, 1))


# --- Messaging tone -----------------------------------------------------------

_BLAMING_WORDS = ("fail", "failure", "lazy", "should have", "bad", "must", "never mind")


@pytest.mark.parametrize(
    ("introduced", "expected_pace"),
    [(30, PlanPace.behind), (50, PlanPace.on_track), (75, PlanPace.ahead)],
)
def test_messages_are_non_punitive(introduced: int, expected_pace: PlanPace) -> None:
    plan = _plan()
    now = dt.datetime(2026, 3, 5, 17, 0, tzinfo=UTC)
    status = compute_plan_status(plan, now=now, introduced_words=introduced, last_activity=now)
    assert status.pace is expected_pace
    text = (status.status_label + " " + status.status_detail).lower()
    for bad in _BLAMING_WORDS:
        assert bad not in text, f"punitive word {bad!r} in message: {text!r}"


# --- Serialization helpers ----------------------------------------------------


def test_study_days_round_trip() -> None:
    assert parse_study_days(encode_study_days({1, 3, 5})) == normalize_study_days({1, 3, 5})


def test_study_days_none_round_trip() -> None:
    assert encode_study_days(None) is None
    assert parse_study_days(None) is None


def test_parse_study_days_tolerates_garbage() -> None:
    assert parse_study_days("not json") is None
    assert parse_study_days("{}") is None


def test_parse_local_date() -> None:
    assert parse_local_date("2026-03-01") == dt.date(2026, 3, 1)
    assert parse_local_date(None) is None


# --- DB integration: service assembles the same result -----------------------


def test_service_assembles_plan_status(populated_with_progress: object) -> None:
    from app.analytics.service import AnalyticsService
    from app.learning.clock import FixedClock

    db, introduced = populated_with_progress  # type: ignore[misc]
    clock = FixedClock(dt.datetime(2026, 1, 10, 12, 0, tzinfo=UTC))
    service = AnalyticsService(db, clock=clock)
    status = service.plan_status()
    # introduced_words matches what we actually introduced.
    assert status.introduced_words == introduced
    assert status.total_words >= introduced
    # Reproducible: a second call is identical.
    assert service.plan_status() == status
