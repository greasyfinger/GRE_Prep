"""Learner-settings singleton access.

The MVP is single-user, so there is exactly one :class:`LearnerSettings` row.
This service is the one place that lazily creates it (seeded from the app's
configured defaults) and updates the study-plan fields. Keeping creation here
means analytics/API callers never have to worry about a missing row.
"""

from __future__ import annotations

import datetime as dt
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.study_plan import encode_study_days
from app.config import get_settings
from app.learning.models import LearnerSettings


def get_or_create_settings(session: Session) -> LearnerSettings:
    """Return the singleton learner settings, creating it if absent."""
    row = session.scalars(select(LearnerSettings).order_by(LearnerSettings.id).limit(1)).first()
    if row is not None:
        return row
    defaults = get_settings()
    row = LearnerSettings(
        daily_new_limit=defaults.daily_new_limit,
        timezone="UTC",
    )
    session.add(row)
    session.flush()
    return row


def get_or_create_leaderboard_token(session: Session) -> str:
    """Return the learner's leaderboard token, generating it once on first use.

    The token proves ownership of the display name to the remote leaderboard.
    It is a secret: this is the only place it is created, and it is never
    returned by any API, shown in the UI, or logged.
    """
    row = get_or_create_settings(session)
    if not row.leaderboard_token:
        row.leaderboard_token = secrets.token_urlsafe(32)
        session.flush()
    return row.leaderboard_token


def update_plan(
    session: Session,
    *,
    timezone: str | None = None,
    study_days: frozenset[int] | set[int] | None = None,
    daily_target: int | None = None,
    daily_new_limit: int | None = None,
    plan_start_date: dt.date | None = None,
    target_date: dt.date | None = None,
    target_total_words: int | None = None,
    leaderboard_username: str | None = None,
    clear_target_date: bool = False,
) -> LearnerSettings:
    """Update study-plan configuration on the singleton settings row.

    Only provided fields change. ``study_days`` is encoded to JSON. Dates are
    stored as ISO local-date strings. ``clear_target_date`` explicitly removes a
    previously set target (since ``None`` means "leave unchanged").
    """
    row = get_or_create_settings(session)
    if timezone is not None:
        row.timezone = timezone
    if study_days is not None:
        row.study_days = encode_study_days(study_days)
    if daily_target is not None:
        row.daily_target = daily_target
    if daily_new_limit is not None:
        row.daily_new_limit = daily_new_limit
    if plan_start_date is not None:
        row.plan_start_date = plan_start_date.isoformat()
    if clear_target_date:
        row.target_date = None
    elif target_date is not None:
        row.target_date = target_date.isoformat()
    if target_total_words is not None:
        row.target_total_words = target_total_words
    if leaderboard_username is not None:
        # Normalize: blank string clears the name (opts out); otherwise trim.
        cleaned = leaderboard_username.strip()
        row.leaderboard_username = cleaned or None
    session.flush()
    return row
