"""Learner-domain ORM models.

This domain is owned by the learner, never by imports (``docs/ARCHITECTURE.md``
-> Data ownership): a catalog reimport must never delete or overwrite these
rows. The link from scheduler state to a word uses ``ON DELETE RESTRICT`` so a
word that has learner state cannot be hard-deleted out from under it; the
importer only ever *deactivates* words, so this is a belt-and-braces guard.

Review events are append-only: there is no update/delete path in the services,
and idempotency is enforced by a unique ``idempotency_key``.
"""

from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UtcDateTime, utcnow


class Rating(enum.IntEnum):
    """Learner self-rating, matching FSRS grades."""

    again = 1
    hard = 2
    good = 3
    easy = 4


class LearnerSettings(Base, TimestampMixin):
    """Singleton-ish learner configuration (single-user MVP).

    Also carries the *study plan*: the timezone, which weekdays are study days,
    the daily new-word pace, an optional plan start date and target date. These
    drive the schedule-drift analytics (``app.analytics.study_plan``). They are
    plain configuration; analytics derives ahead/behind purely from them plus
    the append-only review history, never the other way round.
    """

    __tablename__ = "learner_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    daily_new_limit: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    # FSRS algorithm identity, persisted so schedules are reproducible.
    scheduler_algorithm: Mapped[str] = mapped_column(String(50), default="fsrs", nullable=False)
    scheduler_version: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    desired_retention: Mapped[float] = mapped_column(Float, default=0.9, nullable=False)

    # --- Study plan -----------------------------------------------------------
    # ISO weekdays (1=Mon..7=Sun) the learner studies on, JSON-encoded. Empty /
    # null means every day. Stored as text for SQLite portability.
    study_days: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Target new-words-per-study-day pace. Defaults to daily_new_limit when unset.
    daily_target: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Local calendar dates (ISO ``YYYY-MM-DD``) for plan bounds. Local, not UTC:
    # the plan is a human calendar artifact interpreted in ``timezone``.
    plan_start_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    target_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # Optional explicit total words goal; defaults to the active catalog size.
    target_total_words: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        CheckConstraint("daily_new_limit >= 0", name="ck_daily_new_limit_nonneg"),
        CheckConstraint(
            "desired_retention > 0 AND desired_retention < 1",
            name="ck_desired_retention_range",
        ),
        CheckConstraint("daily_target IS NULL OR daily_target >= 0", name="ck_daily_target_nonneg"),
        CheckConstraint(
            "target_total_words IS NULL OR target_total_words >= 0",
            name="ck_target_total_nonneg",
        ),
    )


class CardState(enum.StrEnum):
    """Derived-friendly FSRS lifecycle state."""

    new = "new"
    learning = "learning"
    review = "review"
    relearning = "relearning"


class SchedulerState(Base, TimestampMixin):
    """Persisted FSRS card for one word (the scheduler's source of truth).

    One row per word once it has been introduced. Stores the serialized FSRS
    card plus denormalized fields (``state``, ``due``) for efficient pile
    queries. ``RESTRICT`` prevents deleting a word that has learner state.
    """

    __tablename__ = "scheduler_states"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    state: Mapped[str] = mapped_column(String(20), default=CardState.new.value, nullable=False)
    due: Mapped[dt.datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    stability: Mapped[float | None] = mapped_column(Float, nullable=True)
    difficulty: Mapped[float | None] = mapped_column(Float, nullable=True)
    step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_review: Mapped[dt.datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    reps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lapses: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Full serialized FSRS card (JSON) so we can reconstruct exact algorithm state.
    card_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    algorithm: Mapped[str] = mapped_column(String(50), default="fsrs", nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    introduced_at: Mapped[dt.datetime | None] = mapped_column(UtcDateTime(), nullable=True)

    reviews: Mapped[list[ReviewEvent]] = relationship(back_populates="scheduler_state")


class StudySession(Base, TimestampMixin):
    """A learn or review session grouping a run of review events."""

    __tablename__ = "study_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # learn | review
    started_at: Mapped[dt.datetime] = mapped_column(UtcDateTime(), default=utcnow, nullable=False)
    ended_at: Mapped[dt.datetime | None] = mapped_column(UtcDateTime(), nullable=True)

    reviews: Mapped[list[ReviewEvent]] = relationship(back_populates="session")


class ReviewEvent(Base):
    """An append-only record of one graded review.

    Rows are never updated or deleted by services. Duplicate submissions are
    prevented by the unique ``idempotency_key``. Enough scheduler context is
    captured (before/after) to audit or replay schedules.
    """

    __tablename__ = "review_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    scheduler_state_id: Mapped[int | None] = mapped_column(
        ForeignKey("scheduler_states.id", ondelete="RESTRICT"), nullable=True
    )
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("study_sessions.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    mode: Mapped[str] = mapped_column(String(30), nullable=False)  # learn|recall|mcq|...
    is_correct: Mapped[bool | None] = mapped_column(nullable=True)
    reviewed_at: Mapped[dt.datetime] = mapped_column(UtcDateTime(), default=utcnow, nullable=False)
    # Scheduler transition captured for audit/replay.
    state_before: Mapped[str | None] = mapped_column(String(20), nullable=True)
    state_after: Mapped[str | None] = mapped_column(String(20), nullable=True)
    due_before: Mapped[dt.datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    due_after: Mapped[dt.datetime | None] = mapped_column(UtcDateTime(), nullable=True)

    scheduler_state: Mapped[SchedulerState | None] = relationship(back_populates="reviews")
    session: Mapped[StudySession | None] = relationship(back_populates="reviews")

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_review_idempotency_key"),
        CheckConstraint("rating >= 1 AND rating <= 4", name="ck_review_rating_range"),
    )


class Note(Base, TimestampMixin):
    """A learner's free-text note about a word."""

    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
