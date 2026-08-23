"""Daily study queue ordering.

Priority (``docs/ARCHITECTURE.md`` -> Scheduling):

1. Due learning/relearning items.
2. Overdue review items, most overdue first (by lateness).
3. Review items due today (now).
4. New cards, up to the daily limit.

Learning/relearning and overdue items therefore always precede due-today and
new items. The new-card slice is the only part bounded by a limit; due and
overdue work is never dropped, so due work cannot silently disappear.
"""

from __future__ import annotations

import datetime as dt
import enum
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Word
from app.learning.clock import Clock, SystemClock
from app.learning.models import CardState, SchedulerState


class QueueReason(enum.StrEnum):
    learning = "learning"  # due learning/relearning
    overdue = "overdue"  # overdue review
    due_today = "due_today"  # review due now
    new = "new"  # not yet introduced


@dataclass(frozen=True)
class QueueItem:
    word_id: int
    slug: str
    reason: QueueReason
    due: dt.datetime | None


class QueueService:
    def __init__(self, session: Session, clock: Clock | None = None) -> None:
        self._session = session
        self._clock = clock or SystemClock()

    def _now(self) -> dt.datetime:
        return self._clock.now().astimezone(dt.UTC)

    def build_queue(self, *, new_limit: int) -> list[QueueItem]:
        now = self._now()
        items: list[QueueItem] = []

        # Tiers 1-3: due learning/relearning, overdue review, review due now.
        # Backlogged words are excluded from the review queue: a word the
        # learner has moved to Backlog must never surface here until they
        # explicitly return it to Learned.
        due_stmt = (
            select(Word, SchedulerState)
            .join(SchedulerState, SchedulerState.word_id == Word.id)
            .where(Word.is_active.is_(True))
            .where(SchedulerState.in_backlog.is_(False))
            .where(SchedulerState.due.is_not(None))
            .where(SchedulerState.due <= now)
            .where(
                SchedulerState.state.in_(
                    [
                        CardState.learning.value,
                        CardState.relearning.value,
                        CardState.review.value,
                    ]
                )
            )
            .order_by(SchedulerState.due)
        )
        for word, state in self._session.execute(due_stmt):
            if state.state in (CardState.learning.value, CardState.relearning.value):
                reason = QueueReason.learning
            elif state.due is not None and state.due < now:
                reason = QueueReason.overdue
            else:
                reason = QueueReason.due_today
            items.append(QueueItem(word_id=word.id, slug=word.slug, reason=reason, due=state.due))

        # Stable tier ordering: learning first, then overdue (most late first),
        # then due-today. Within a tier, earlier due first.
        tier_rank = {
            QueueReason.learning: 0,
            QueueReason.overdue: 1,
            QueueReason.due_today: 2,
        }
        items.sort(
            key=lambda it: (
                tier_rank[it.reason],
                it.due or now,
            )
        )

        # Tier 4: new cards up to the daily limit.
        if new_limit > 0:
            new_stmt = (
                select(Word)
                .outerjoin(SchedulerState, SchedulerState.word_id == Word.id)
                .where(Word.is_active.is_(True))
                .where(
                    (SchedulerState.id.is_(None)) | (SchedulerState.state == CardState.new.value)
                )
                .order_by(Word.group_number, Word.id)
                .limit(new_limit)
            )
            for word in self._session.scalars(new_stmt):
                items.append(
                    QueueItem(word_id=word.id, slug=word.slug, reason=QueueReason.new, due=None)
                )

        return items

    def next_item(self, *, new_limit: int) -> QueueItem | None:
        queue = self.build_queue(new_limit=new_limit)
        return queue[0] if queue else None
