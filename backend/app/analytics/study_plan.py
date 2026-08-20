"""Study-plan schedule drift: expected vs. actual progress, ahead/behind, pace.

The plan is configuration (weekdays, daily target, start/target dates, total
goal). Given the plan, the learner's timezone, "now", the count of words
actually introduced, and the last activity instant, this computes a factual,
reproducible status:

- expected words by end of today (elapsed study days x daily target, capped),
- ahead/behind in words and in whole study days,
- days since last activity,
- a projected completion date at the current observed pace, and
- whether that projection meets an optional target date.

Determinism: every output is a pure function of the plan, the clock instant, and
the two learner-derived counts (introduced words, last-activity instant). No
randomness, no wall-clock reads. That satisfies the acceptance criterion that
"ahead/behind values are reproducible from plan/history".

Messaging (``status_label`` / ``status_detail``) is intentionally factual and
non-punitive: it states the gap and a neutral next step, never blame.
"""

from __future__ import annotations

import datetime as dt
import json
import math
from dataclasses import dataclass
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.analytics.calendar import (
    count_study_days,
    local_date,
    normalize_study_days,
    resolve_timezone,
)


class PlanPace(StrEnum):
    """Coarse drift classification used for messaging and UI accents."""

    on_track = "on_track"
    ahead = "ahead"
    behind = "behind"
    complete = "complete"
    not_started = "not_started"


@dataclass(frozen=True)
class StudyPlan:
    """A validated, timezone-aware study plan.

    ``daily_target`` is words per *study day*. ``study_days`` is the set of ISO
    weekdays studied (empty == every day). ``start_date`` defaults to the plan's
    first day; ``target_date`` is optional. ``total_words`` is the completion
    goal (defaults to the active catalog size at assembly time).
    """

    timezone: ZoneInfo
    study_days: frozenset[int]
    daily_target: int
    total_words: int
    start_date: dt.date
    target_date: dt.date | None = None

    @classmethod
    def build(
        cls,
        *,
        timezone: str,
        study_days: frozenset[int] | set[int] | None,
        daily_target: int,
        total_words: int,
        start_date: dt.date,
        target_date: dt.date | None = None,
    ) -> StudyPlan:
        if daily_target < 0:
            raise ValueError("daily_target must be non-negative")
        if total_words < 0:
            raise ValueError("total_words must be non-negative")
        if target_date is not None and target_date < start_date:
            raise ValueError("target_date must not precede start_date")
        return cls(
            timezone=resolve_timezone(timezone),
            study_days=normalize_study_days(study_days),
            daily_target=daily_target,
            total_words=total_words,
            start_date=start_date,
            target_date=target_date,
        )


@dataclass(frozen=True)
class PlanStatus:
    """Derived study-plan status. All counts are reproducible from inputs."""

    today: dt.date
    start_date: dt.date
    target_date: dt.date | None
    total_words: int
    daily_target: int
    introduced_words: int
    elapsed_study_days: int
    expected_words: int
    remaining_words: int
    ahead_by_words: int  # positive = ahead of plan, negative = behind
    drift_study_days: int  # positive = ahead, negative = behind (whole study days)
    days_since_activity: int | None  # None when there has never been activity
    inactive: bool
    projected_completion_date: dt.date | None
    required_daily_pace: float | None  # to hit target_date, if set and reachable
    meets_target: bool | None  # projection vs target_date; None if no target
    pace: PlanPace
    status_label: str
    status_detail: str


# Consider the learner "inactive" after this many days with no review activity.
_INACTIVITY_THRESHOLD_DAYS = 3


def _pluralize(n: int, singular: str) -> str:
    return f"{n} {singular}" if n == 1 else f"{n} {singular}s"


def compute_plan_status(
    plan: StudyPlan,
    *,
    now: dt.datetime,
    introduced_words: int,
    last_activity: dt.datetime | None,
) -> PlanStatus:
    """Compute schedule drift for ``plan`` at instant ``now`` (UTC-aware).

    ``introduced_words`` is how many catalog words have been introduced so far;
    ``last_activity`` is the most recent review instant (or None). Both come
    from the append-only history, so the result replays exactly.
    """
    tz = plan.timezone
    today = local_date(now, tz)

    # Elapsed study days *including today* if today is itself a study day: the
    # target for a study day is expected to be met by end of that day.
    if today < plan.start_date:
        elapsed_study_days = 0
    else:
        elapsed_study_days = count_study_days(
            plan.start_date, today, plan.study_days, inclusive_start=True, inclusive_end=True
        )

    expected_uncapped = elapsed_study_days * plan.daily_target
    expected_words = min(expected_uncapped, plan.total_words)
    introduced = min(introduced_words, plan.total_words)
    remaining_words = max(plan.total_words - introduced, 0)
    ahead_by_words = introduced - expected_words

    # Express drift in whole study days at the configured pace. Floor division
    # gives the natural reading: behind by 5 words at a pace of 10/day is
    # ``-5 // 10 == -1`` (one study day behind); ahead by 5 is ``5 // 10 == 0``
    # (less than a full day of buffer). Zero pace means no day-denominated drift.
    drift_study_days = int(ahead_by_words // plan.daily_target) if plan.daily_target > 0 else 0

    # Days since last activity, in local calendar days.
    if last_activity is None:
        days_since_activity: int | None = None
    else:
        days_since_activity = (today - local_date(last_activity, tz)).days
    inactive = days_since_activity is not None and days_since_activity >= _INACTIVITY_THRESHOLD_DAYS

    # Projected completion at the configured pace (target is the planned pace).
    projected_completion_date: dt.date | None = None
    if remaining_words > 0 and plan.daily_target > 0:
        needed_study_days = math.ceil(remaining_words / plan.daily_target)
        projected_completion_date = _advance_study_days(today, needed_study_days, plan.study_days)
    elif remaining_words == 0:
        projected_completion_date = today

    # Required pace to still hit a target date, if one is set and future.
    required_daily_pace: float | None = None
    meets_target: bool | None = None
    if plan.target_date is not None:
        meets_target = (
            projected_completion_date is not None and projected_completion_date <= plan.target_date
        )
        if remaining_words > 0:
            study_days_left = count_study_days(
                today, plan.target_date, plan.study_days, inclusive_start=True, inclusive_end=True
            )
            required_daily_pace = (
                remaining_words / study_days_left if study_days_left > 0 else float("inf")
            )
        else:
            required_daily_pace = 0.0

    pace, label, detail = _classify(
        introduced=introduced,
        total_words=plan.total_words,
        ahead_by_words=ahead_by_words,
        drift_study_days=drift_study_days,
        elapsed_study_days=elapsed_study_days,
        today=today,
        start_date=plan.start_date,
        inactive=inactive,
        days_since_activity=days_since_activity,
    )

    return PlanStatus(
        today=today,
        start_date=plan.start_date,
        target_date=plan.target_date,
        total_words=plan.total_words,
        daily_target=plan.daily_target,
        introduced_words=introduced,
        elapsed_study_days=elapsed_study_days,
        expected_words=expected_words,
        remaining_words=remaining_words,
        ahead_by_words=ahead_by_words,
        drift_study_days=drift_study_days,
        days_since_activity=days_since_activity,
        inactive=inactive,
        projected_completion_date=projected_completion_date,
        required_daily_pace=required_daily_pace,
        meets_target=meets_target,
        pace=pace,
        status_label=label,
        status_detail=detail,
    )


def _advance_study_days(
    start: dt.date, study_days_needed: int, study_days: frozenset[int]
) -> dt.date:
    """Return the date on which the ``study_days_needed``-th study day lands.

    Counting begins the day *after* ``start`` so the projection is "the date by
    which the remaining work is done", not counting today (already accounted for
    in the elapsed figure).
    """
    if study_days_needed <= 0:
        return start
    cursor = start
    remaining = study_days_needed
    # Bound the loop defensively: at most 7 calendar days per study day.
    guard = study_days_needed * 7 + 7
    while remaining > 0 and guard > 0:
        cursor += dt.timedelta(days=1)
        if cursor.isoweekday() in study_days:
            remaining -= 1
        guard -= 1
    return cursor


def _classify(
    *,
    introduced: int,
    total_words: int,
    ahead_by_words: int,
    drift_study_days: int,
    elapsed_study_days: int,
    today: dt.date,
    start_date: dt.date,
    inactive: bool,
    days_since_activity: int | None,
) -> tuple[PlanPace, str, str]:
    """Classify drift and phrase a factual, non-punitive message."""
    if total_words > 0 and introduced >= total_words:
        return (
            PlanPace.complete,
            "Catalog complete",
            f"All {total_words} words introduced. Reviews keep them retained.",
        )
    if today < start_date:
        return (
            PlanPace.not_started,
            "Plan not started",
            f"Your plan begins {start_date.isoformat()}.",
        )
    if elapsed_study_days == 0:
        return (
            PlanPace.on_track,
            "Getting started",
            "Today is your first study day. Introduce your first words when ready.",
        )
    # First study day with nothing introduced yet: don't declare the learner
    # "behind" before they've had a chance to study today. This keeps day-one
    # non-punitive without hiding drift on any later day.
    if elapsed_study_days == 1 and introduced == 0 and days_since_activity is None:
        return (
            PlanPace.on_track,
            "Getting started",
            "Your first study day. Introduce your first words when ready.",
        )

    inactivity_note = ""
    if inactive and days_since_activity is not None:
        inactivity_note = (
            f" No reviews in {_pluralize(days_since_activity, 'day')}; "
            "a short session picks things back up."
        )

    if ahead_by_words > 0:
        days_txt = (
            f" (about {_pluralize(abs(drift_study_days), 'study day')} of buffer)"
            if drift_study_days
            else ""
        )
        return (
            PlanPace.ahead,
            "Ahead of plan",
            f"Ahead by {_pluralize(ahead_by_words, 'word')}{days_txt}." + inactivity_note,
        )
    if ahead_by_words < 0:
        behind = abs(ahead_by_words)
        days_txt = (
            f" (about {_pluralize(abs(drift_study_days), 'study day')})" if drift_study_days else ""
        )
        return (
            PlanPace.behind,
            "Behind plan",
            f"Behind by {_pluralize(behind, 'word')}{days_txt}. "
            "A focused session brings you back to pace." + inactivity_note,
        )
    return (
        PlanPace.on_track,
        "On pace",
        f"On plan: {introduced} of {total_words} words introduced." + inactivity_note,
    )


# --- Serialization helpers for the plan config on LearnerSettings -------------


def parse_study_days(raw: str | None) -> frozenset[int] | None:
    """Parse the JSON-encoded weekday set stored on LearnerSettings.

    Returns ``None`` for null/empty (meaning "every day"). Invalid JSON is
    treated as unset rather than crashing analytics.
    """
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(value, list):
        return None
    try:
        days = {int(d) for d in value}
    except (ValueError, TypeError):
        return None
    return normalize_study_days(days) if days else None


def encode_study_days(days: frozenset[int] | set[int] | None) -> str | None:
    """Encode a weekday set for storage; ``None``/empty stores as null."""
    if not days:
        return None
    return json.dumps(sorted(days))


def parse_local_date(raw: str | None) -> dt.date | None:
    if not raw:
        return None
    return dt.date.fromisoformat(raw)
