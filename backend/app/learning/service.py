"""Study service: orchestrates scheduling and append-only review recording.

This is the transactional seam the API calls into. It owns two operations:

- **submit_review**: apply a rating to a word, updating (or creating) its
  scheduler state and appending exactly one review event. Idempotent by
  ``idempotency_key``: a repeated submission returns the original event and
  makes no further scheduler change.

The LLM never calls into this module; scheduling and progress are owned here.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Word
from app.learning.clock import Clock, SystemClock
from app.learning.models import CardState, Rating, ReviewEvent, SchedulerState
from app.learning.scheduler import FsrsSchedulerAdapter


class WordNotFoundError(LookupError):
    pass


class InactiveWordError(ValueError):
    pass


@dataclass(frozen=True)
class ReviewSubmission:
    event: ReviewEvent
    state: SchedulerState
    created: bool  # False when this was an idempotent replay


class StudyService:
    def __init__(self, session: Session, clock: Clock | None = None) -> None:
        self._session = session
        self._clock = clock or SystemClock()
        self._scheduler = FsrsSchedulerAdapter(clock=self._clock)

    def _now(self) -> dt.datetime:
        return self._clock.now().astimezone(dt.UTC)

    def get_state(self, word_id: int) -> SchedulerState | None:
        return self._session.scalars(
            select(SchedulerState).where(SchedulerState.word_id == word_id)
        ).one_or_none()

    def submit_review(
        self,
        *,
        word_id: int,
        rating: Rating,
        idempotency_key: str,
        mode: str,
        session_id: int | None = None,
        reviewed_at: dt.datetime | None = None,
    ) -> ReviewSubmission:
        """Apply a rating and append a review event (idempotent).

        A repeated ``idempotency_key`` returns the original event without
        re-applying the schedule change.
        """
        existing = self._session.scalars(
            select(ReviewEvent).where(ReviewEvent.idempotency_key == idempotency_key)
        ).one_or_none()
        if existing is not None:
            state = self.get_state(word_id)
            assert state is not None  # a recorded review implies a state exists
            return ReviewSubmission(event=existing, state=state, created=False)

        word = self._session.get(Word, word_id)
        if word is None:
            raise WordNotFoundError(f"word {word_id} not found")
        if not word.is_active:
            raise InactiveWordError(f"word {word_id} is inactive")

        instant = (reviewed_at or self._now()).astimezone(dt.UTC)

        state = self.get_state(word_id)
        is_new = state is None
        if state is None:
            state = SchedulerState(
                word_id=word_id,
                state=CardState.new.value,
                reps=0,
                lapses=0,
                introduced_at=instant,
            )
            self._session.add(state)

        state_before = state.state
        due_before = state.due
        outcome = self._scheduler.review(state, rating, reviewed_at=instant)
        self._session.flush()

        event = ReviewEvent(
            word_id=word_id,
            scheduler_state_id=state.id,
            session_id=session_id,
            idempotency_key=idempotency_key,
            rating=int(rating),
            mode=mode,
            is_correct=outcome.is_correct,
            reviewed_at=instant,
            state_before=None if is_new else state_before,
            state_after=outcome.state.value,
            due_before=due_before,
            due_after=outcome.due,
        )
        self._session.add(event)
        self._session.flush()
        return ReviewSubmission(event=event, state=state, created=True)
