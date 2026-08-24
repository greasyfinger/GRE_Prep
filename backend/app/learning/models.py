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
    Boolean,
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
    """FSRS grade (1..4). Produced by the judge or a human override — never learner self-rating."""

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

    # --- Leaderboard identity (opt-in shared scoreboard) ----------------------
    # Display name the learner claims on the shared leaderboard. User data,
    # editable via plan settings. Empty/NULL means the learner hasn't chosen one
    # yet (sync is a no-op until set).
    leaderboard_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Per-learner secret that proves ownership of the display name to the remote
    # leaderboard. Generated once, stored locally, and sent with every sync. It
    # is a SECRET: never returned by any API, never shown in the UI, never logged.
    leaderboard_token: Mapped[str | None] = mapped_column(String(128), nullable=True)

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
    # Backlog flag — the ONE stored boolean that is NOT purely derived from FSRS
    # state (AGENTS.md intentional deviation for a manual-only marker).  A word
    # that has been manually moved to Backlog keeps its FSRS schedule intact but
    # is excluded from the review queue until the learner returns it to Learned.
    in_backlog: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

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


class UnderstandingAttempt(Base):
    """An append-only record of one graded understanding attempt (M4-003).

    When a learner types what they think a word means, the judge grades that
    text against the curated definition and the grade drives FSRS. This row is
    the persisted, attributable, auditable record of that judgement:

    - ``understanding_text`` is exactly what the learner typed.
    - ``judge_grade`` is the grade the judge returned (``again|hard|good|easy``),
      or ``NULL`` when the attempt was recorded *ungraded* (judge unavailable).
    - ``human_override_grade`` lets a human correct the judge. When set, it is
      the authoritative grade downstream reads use.
    - The judge ``model``/``prompt``/``schema``/``rubric`` versions make every
      FSRS-driving grade traceable to the exact contract that produced it.
    - ``review_event_id`` links to the :class:`ReviewEvent` this attempt drove
      (``NULL`` for an ungraded attempt that changed no schedule).

    Rows are never updated by services except to set ``human_override_grade``
    (an explicit, audited human correction); they are never deleted, and a
    catalog reimport never touches them.
    """

    __tablename__ = "understanding_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("study_sessions.id", ondelete="SET NULL"), nullable=True
    )
    review_event_id: Mapped[int | None] = mapped_column(
        ForeignKey("review_events.id", ondelete="SET NULL"), nullable=True
    )
    # Idempotency lives on the attempt (an ungraded attempt has no ReviewEvent
    # but still must dedup retries of a single submission).
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    understanding_text: Mapped[str] = mapped_column(Text, nullable=False)
    # Judge grade as the Rating int (1..4), or NULL when recorded ungraded.
    judge_grade: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Authoritative human correction of the judge grade (Rating int), or NULL.
    human_override_grade: Mapped[int | None] = mapped_column(Integer, nullable=True)
    correction: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # Matched/missed sense points, JSON-encoded text lists (SQLite-portable).
    matched_points: Mapped[str | None] = mapped_column(Text, nullable=True)
    missed_points: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    graded: Mapped[bool] = mapped_column(default=False, nullable=False)
    # True when the learner explicitly submitted no answer (a self-declared
    # blank / "I don't know" during review). Such attempts apply the lowest FSRS
    # rating without consulting the judge, so they are distinguishable from a
    # graded understanding and from an ungraded (judge-unavailable) attempt.
    skipped: Mapped[bool] = mapped_column(default=False, nullable=False)
    # Judge provenance (attributable): which model + contract produced the grade.
    judge_model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    judge_prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    judge_schema_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    judge_rubric_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reviewed_at: Mapped[dt.datetime] = mapped_column(UtcDateTime(), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_understanding_idempotency_key"),
        CheckConstraint(
            "judge_grade IS NULL OR (judge_grade >= 1 AND judge_grade <= 4)",
            name="ck_understanding_judge_grade_range",
        ),
        CheckConstraint(
            "human_override_grade IS NULL OR "
            "(human_override_grade >= 1 AND human_override_grade <= 4)",
            name="ck_understanding_override_grade_range",
        ),
    )

    @property
    def effective_grade(self) -> int | None:
        """The authoritative grade: human override wins over the judge grade."""
        if self.human_override_grade is not None:
            return self.human_override_grade
        return self.judge_grade
