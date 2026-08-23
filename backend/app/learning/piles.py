"""Derived piles and section views over the study corpus.

Piles are *views* over one scheduler state, never independently stored
(``AGENTS.md`` invariants):

- **Not Done**: active words never introduced (no scheduler state, or state=new).
- **Revision**: learning/relearning, or due/overdue review items.
- **Done**: introduced review items that are not currently due.

Every active word is in exactly one pile at any instant, so the three counts
sum to the active-word count. Counts are computed exactly and independently of
any display limit, so truncating a list can never hide overdue work.

Section views (for the Learn / Learned / Backlog UI model):

- **to_learn** == ``not_done`` (never introduced).
- **learned**  == introduced AND NOT in_backlog (the review cycle).
- **backlog**  == introduced AND in_backlog == True.

``in_backlog`` is the ONE stored boolean that is not purely derived from FSRS
state (AGENTS.md intentional deviation for a manual-only marker).  The
existing ``revision`` / ``done`` pile values are preserved so that analytics
that read pile counts are not broken.

Section enum values:

- ``Section.to_learn``
- ``Section.learned``
- ``Section.backlog``
"""

from __future__ import annotations

import datetime as dt
import enum
from dataclasses import dataclass

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.catalog.models import Word
from app.learning.clock import Clock, SystemClock
from app.learning.models import CardState, SchedulerState


class Pile(enum.StrEnum):
    not_done = "not_done"
    revision = "revision"
    done = "done"


class Section(enum.StrEnum):
    """User-facing sections (Learn / Learned / Backlog model).

    These map directly to the three mutually-exclusive learner-facing views:
    - ``to_learn``  — never introduced (same as ``Pile.not_done``).
    - ``learned``   — introduced AND NOT in_backlog (the review cycle).
    - ``backlog``   — introduced AND in_backlog.
    """

    to_learn = "to_learn"
    learned = "learned"
    backlog = "backlog"


@dataclass(frozen=True)
class PileCounts:
    not_done: int
    revision: int
    done: int
    overdue: int  # subset of revision that is past due (never hidden)

    @property
    def total(self) -> int:
        return self.not_done + self.revision + self.done


@dataclass(frozen=True)
class SectionCounts:
    """Exact counts for the three user-facing sections."""

    to_learn: int
    learned: int
    backlog: int

    @property
    def total(self) -> int:
        return self.to_learn + self.learned + self.backlog


# --- Predicate builders (shared by list and count queries) -------------------


def _active_words() -> Select[tuple[Word]]:
    return select(Word).where(Word.is_active.is_(True))


def _not_done_query() -> Select[tuple[Word]]:
    """Active words with no scheduler state, or a state still marked new."""
    return (
        _active_words()
        .outerjoin(SchedulerState, SchedulerState.word_id == Word.id)
        .where(
            or_(
                SchedulerState.id.is_(None),
                SchedulerState.state == CardState.new.value,
            )
        )
    )


def _revision_condition(now: dt.datetime) -> ColumnElement[bool]:
    """Learning/relearning, or a review card that is due/overdue."""
    return or_(
        SchedulerState.state.in_([CardState.learning.value, CardState.relearning.value]),
        and_(
            SchedulerState.state == CardState.review.value,
            SchedulerState.due.is_not(None),
            SchedulerState.due <= now,
        ),
    )


def _revision_query(now: dt.datetime) -> Select[tuple[Word]]:
    return (
        _active_words()
        .join(SchedulerState, SchedulerState.word_id == Word.id)
        .where(SchedulerState.state != CardState.new.value)
        .where(_revision_condition(now))
    )


def _done_query(now: dt.datetime) -> Select[tuple[Word]]:
    """Introduced review cards that are not currently due."""
    return (
        _active_words()
        .join(SchedulerState, SchedulerState.word_id == Word.id)
        .where(SchedulerState.state == CardState.review.value)
        .where(or_(SchedulerState.due.is_(None), SchedulerState.due > now))
    )


# --- Section query builders --------------------------------------------------


def _to_learn_query() -> Select[tuple[Word]]:
    """Words not yet introduced — identical to not_done."""
    return _not_done_query()


def _learned_query() -> Select[tuple[Word]]:
    """Introduced words NOT in backlog (the active review cycle)."""
    return (
        _active_words()
        .join(SchedulerState, SchedulerState.word_id == Word.id)
        .where(SchedulerState.state != CardState.new.value)
        .where(SchedulerState.in_backlog.is_(False))
    )


def _backlog_query() -> Select[tuple[Word]]:
    """Introduced words with in_backlog == True."""
    return (
        _active_words()
        .join(SchedulerState, SchedulerState.word_id == Word.id)
        .where(SchedulerState.state != CardState.new.value)
        .where(SchedulerState.in_backlog.is_(True))
    )


# --- Public API --------------------------------------------------------------


class PileService:
    def __init__(self, session: Session, clock: Clock | None = None) -> None:
        self._session = session
        self._clock = clock or SystemClock()

    def _now(self) -> dt.datetime:
        return self._clock.now().astimezone(dt.UTC)

    def counts(self) -> PileCounts:
        now = self._now()
        session = self._session

        def _count(stmt: Select[tuple[Word]]) -> int:
            return session.scalar(select(func.count()).select_from(stmt.subquery())) or 0

        overdue_stmt = (
            _active_words()
            .join(SchedulerState, SchedulerState.word_id == Word.id)
            .where(SchedulerState.state == CardState.review.value)
            .where(SchedulerState.due.is_not(None))
            .where(SchedulerState.due <= now)
        )
        return PileCounts(
            not_done=_count(_not_done_query()),
            revision=_count(_revision_query(now)),
            done=_count(_done_query(now)),
            overdue=_count(overdue_stmt),
        )

    def section_counts(self) -> SectionCounts:
        """Exact counts for the three user-facing sections (To Learn / Learned / Backlog).

        Counts are independent of any display limit so a truncated list can
        never under-report the true size of a section.
        """
        session = self._session

        def _count(stmt: Select[tuple[Word]]) -> int:
            return session.scalar(select(func.count()).select_from(stmt.subquery())) or 0

        return SectionCounts(
            to_learn=_count(_to_learn_query()),
            learned=_count(_learned_query()),
            backlog=_count(_backlog_query()),
        )

    def list_pile(self, pile: Pile, *, limit: int | None = None, offset: int = 0) -> list[Word]:
        now = self._now()
        stmt = {
            Pile.not_done: _not_done_query().order_by(Word.group_number, Word.id),
            Pile.revision: _revision_query(now).order_by(SchedulerState.due, Word.id),
            Pile.done: _done_query(now).order_by(SchedulerState.due, Word.id),
        }[pile]
        if offset:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self._session.scalars(stmt))

    def list_section(
        self, section: Section, *, limit: int | None = None, offset: int = 0
    ) -> list[Word]:
        """Return words in the given user-facing section.

        ``to_learn`` is ordered by group/id (same as not_done).
        ``learned``  is ordered by scheduler due date then word id.
        ``backlog``  is ordered by word group/id for re-study ordering.
        """
        stmt: Select[tuple[Word]]
        if section == Section.to_learn:
            stmt = _to_learn_query().order_by(Word.group_number, Word.id)
        elif section == Section.learned:
            stmt = _learned_query().order_by(SchedulerState.due, Word.id)
        elif section == Section.backlog:
            stmt = _backlog_query().order_by(Word.group_number, Word.id)
        else:
            raise ValueError(f"unknown section {section!r}")  # pragma: no cover
        if offset:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self._session.scalars(stmt))
