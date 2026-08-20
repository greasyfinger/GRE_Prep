"""DB-backed analytics service.

Assembles domain inputs (study plan, introduced-word count, last activity) from
persisted state and delegates the arithmetic to the pure functions in
``study_plan`` and ``metrics``. This service reads only; it never mutates
learner progress.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.study_plan import (
    PlanStatus,
    StudyPlan,
    compute_plan_status,
    parse_local_date,
    parse_study_days,
)
from app.catalog.models import Word
from app.learning.clock import Clock, SystemClock
from app.learning.models import CardState, ReviewEvent, SchedulerState
from app.learning.settings_service import get_or_create_settings


class AnalyticsService:
    def __init__(self, session: Session, clock: Clock | None = None) -> None:
        self._session = session
        self._clock = clock or SystemClock()

    def _now(self) -> dt.datetime:
        return self._clock.now().astimezone(dt.UTC)

    # --- Inputs ---------------------------------------------------------------

    def active_word_count(self) -> int:
        return (
            self._session.scalar(
                select(func.count()).select_from(Word).where(Word.is_active.is_(True))
            )
            or 0
        )

    def introduced_word_count(self) -> int:
        """Active words that have progressed past ``new`` (been introduced).

        Counts scheduler states for active words whose lifecycle state is not
        ``new``. This is exactly "words the learner has started", the numerator
        for plan progress.
        """
        return (
            self._session.scalar(
                select(func.count())
                .select_from(SchedulerState)
                .join(Word, Word.id == SchedulerState.word_id)
                .where(Word.is_active.is_(True))
                .where(SchedulerState.state != CardState.new.value)
            )
            or 0
        )

    def last_activity(self) -> dt.datetime | None:
        return self._session.scalar(select(func.max(ReviewEvent.reviewed_at)))

    # --- Study plan -----------------------------------------------------------

    def build_plan(self) -> StudyPlan:
        """Construct the effective :class:`StudyPlan` from learner settings.

        Applies documented defaults for any unset field: pace defaults to the
        daily new-word limit; start date defaults to the first review's local
        date (or today if none); total goal defaults to the active catalog size.
        """
        settings = get_or_create_settings(self._session)
        now = self._now()

        daily_target = settings.daily_target
        if daily_target is None:
            daily_target = settings.daily_new_limit

        total_words = settings.target_total_words
        if total_words is None:
            total_words = self.active_word_count()

        study_days = parse_study_days(settings.study_days)

        start_date = parse_local_date(settings.plan_start_date)
        if start_date is None:
            first = self._session.scalar(select(func.min(ReviewEvent.reviewed_at)))
            from app.analytics.calendar import local_date, resolve_timezone

            tz = resolve_timezone(settings.timezone)
            start_date = local_date(first, tz) if first is not None else local_date(now, tz)

        target_date = parse_local_date(settings.target_date)

        return StudyPlan.build(
            timezone=settings.timezone,
            study_days=study_days,
            daily_target=daily_target,
            total_words=total_words,
            start_date=start_date,
            target_date=target_date,
        )

    def plan_status(self) -> PlanStatus:
        plan = self.build_plan()
        return compute_plan_status(
            plan,
            now=self._now(),
            introduced_words=self.introduced_word_count(),
            last_activity=self.last_activity(),
        )
