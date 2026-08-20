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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.catalog.models import Word
from app.learning.clock import Clock, SystemClock
from app.learning.models import CardState, Rating, ReviewEvent, SchedulerState, StudySession
from app.learning.scheduler import FsrsSchedulerAdapter


class WordNotFoundError(LookupError):
    pass


class InactiveWordError(ValueError):
    pass


class SessionNotFoundError(LookupError):
    """Raised when a review references a study session that does not exist."""


class IdempotencyConflictError(ValueError):
    """Raised when an idempotency key is reused for a different word.

    An idempotency key deduplicates retries of a *single* submission, so the
    same key resurfacing for a different word is a client mistake, not a
    replay. Surfacing it as a conflict keeps a stray/colliding key from either
    crashing the request or silently returning some other word's result.
    """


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

        A repeated ``idempotency_key`` for the *same word* returns the original
        event without re-applying the schedule change. The same key reused for
        a *different* word raises :class:`IdempotencyConflictError` rather than
        crashing or silently returning the other word's result.
        """
        existing = self._session.scalars(
            select(ReviewEvent).where(ReviewEvent.idempotency_key == idempotency_key)
        ).one_or_none()
        if existing is not None:
            return self._replay(existing, word_id)

        word = self._session.get(Word, word_id)
        if word is None:
            raise WordNotFoundError(f"word {word_id} not found")
        if not word.is_active:
            raise InactiveWordError(f"word {word_id} is inactive")

        if session_id is not None and self._session.get(StudySession, session_id) is None:
            raise SessionNotFoundError(f"study session {session_id} not found")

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
        try:
            self._session.flush()
        except IntegrityError as exc:
            # A concurrent request inserted the same key between our SELECT and
            # this flush. Recover the winning event and replay it so the
            # duplicate submission stays a no-op instead of a 500.
            self._session.rollback()
            winner = self._session.scalars(
                select(ReviewEvent).where(ReviewEvent.idempotency_key == idempotency_key)
            ).one_or_none()
            if winner is None:
                raise
            return self._replay(winner, word_id, error=exc)
        return ReviewSubmission(event=event, state=state, created=True)

    def _replay(
        self, event: ReviewEvent, word_id: int, *, error: Exception | None = None
    ) -> ReviewSubmission:
        """Return an existing event as an idempotent replay for ``word_id``.

        Rejects a key that already belongs to a different word instead of
        returning that word's state (which would silently drop the caller's
        genuine review, or crash if the caller's word had no state yet).
        """
        if event.word_id != word_id:
            raise IdempotencyConflictError(
                f"idempotency key already used for word {event.word_id}, "
                f"cannot reuse for word {word_id}"
            ) from error
        state = self.get_state(event.word_id)
        assert state is not None  # a recorded review always has a scheduler state
        return ReviewSubmission(event=event, state=state, created=False)
