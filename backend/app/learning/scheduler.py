"""FSRS scheduler adapter.

Wraps the maintained ``fsrs`` package behind domain types so the rest of the
app never imports ``fsrs`` directly. Responsibilities:

- Convert between our persisted :class:`SchedulerState` and an ``fsrs.Card``.
- Apply an Again/Hard/Good/Easy rating at an injected instant (UTC).
- Map FSRS lifecycle states to our :class:`CardState`.
- Record the algorithm name and package version on the state for reproducibility.

The adapter is the *only* owner of scheduling; the LLM never touches it.
"""

from __future__ import annotations

import datetime as dt
import importlib.metadata
import json
from dataclasses import dataclass

from fsrs import Card
from fsrs import Rating as FsrsRating
from fsrs import Scheduler as FsrsScheduler
from fsrs import State as FsrsState

from app.learning.clock import Clock, SystemClock
from app.learning.models import CardState, Rating, SchedulerState

ALGORITHM_NAME = "fsrs"


def algorithm_version() -> str:
    try:
        return importlib.metadata.version("fsrs")
    except importlib.metadata.PackageNotFoundError:  # pragma: no cover
        return "unknown"


_RATING_TO_FSRS = {
    Rating.again: FsrsRating.Again,
    Rating.hard: FsrsRating.Hard,
    Rating.good: FsrsRating.Good,
    Rating.easy: FsrsRating.Easy,
}

_FSRS_STATE_TO_CARD_STATE = {
    FsrsState.Learning: CardState.learning,
    FsrsState.Review: CardState.review,
    FsrsState.Relearning: CardState.relearning,
}


@dataclass(frozen=True)
class ReviewOutcome:
    """The result of applying a rating: the new state fields for persistence."""

    state: CardState
    due: dt.datetime
    stability: float | None
    difficulty: float | None
    step: int | None
    last_review: dt.datetime | None
    reps: int
    lapses: int
    card_json: str
    is_correct: bool


class FsrsSchedulerAdapter:
    """Domain-facing scheduler over the fsrs package."""

    def __init__(self, clock: Clock | None = None, desired_retention: float = 0.9) -> None:
        self._clock = clock or SystemClock()
        self._scheduler = FsrsScheduler(desired_retention=desired_retention)
        self._version = algorithm_version()

    @property
    def version(self) -> str:
        return self._version

    def _card_from_state(self, state: SchedulerState) -> Card:
        if state.card_json:
            return Card.from_dict(json.loads(state.card_json))
        # A brand-new card due now (never reviewed).
        return Card()

    def review(
        self,
        state: SchedulerState,
        rating: Rating,
        *,
        reviewed_at: dt.datetime | None = None,
    ) -> ReviewOutcome:
        """Apply a rating and return the new persisted-state fields.

        ``reviewed_at`` defaults to the injected clock's now (UTC). The passed
        ``SchedulerState`` is mutated in place with the new values and also
        returned via :class:`ReviewOutcome` for auditing.
        """
        instant = (reviewed_at or self._clock.now()).astimezone(dt.UTC)
        card = self._card_from_state(state)

        updated, _log = self._scheduler.review_card(card, _RATING_TO_FSRS[rating], instant)

        card_state = _FSRS_STATE_TO_CARD_STATE[FsrsState(updated.state)]
        due = updated.due.astimezone(dt.UTC)
        # In-memory states created outside a flush may have unset counters;
        # treat them as zero so the adapter works before persistence.
        prior_lapses = state.lapses or 0
        prior_reps = state.reps or 0
        lapses = prior_lapses + (1 if rating is Rating.again else 0)
        reps = prior_reps + 1
        outcome = ReviewOutcome(
            state=card_state,
            due=due,
            stability=updated.stability,
            difficulty=updated.difficulty,
            step=updated.step,
            last_review=(updated.last_review.astimezone(dt.UTC) if updated.last_review else None),
            reps=reps,
            lapses=lapses,
            card_json=json.dumps(updated.to_dict()),
            is_correct=rating is not Rating.again,
        )
        self._apply(state, outcome)
        return outcome

    def _apply(self, state: SchedulerState, outcome: ReviewOutcome) -> None:
        state.state = outcome.state.value
        state.due = outcome.due
        state.stability = outcome.stability
        state.difficulty = outcome.difficulty
        state.step = outcome.step
        state.last_review = outcome.last_review
        state.reps = outcome.reps
        state.lapses = outcome.lapses
        state.card_json = outcome.card_json
        state.algorithm = ALGORITHM_NAME
        state.algorithm_version = self._version

    def introduce(
        self, word_id: int, rating: Rating, *, reviewed_at: dt.datetime | None = None
    ) -> SchedulerState:
        """Create a fresh scheduler state for a new word and apply first rating."""
        instant = (reviewed_at or self._clock.now()).astimezone(dt.UTC)
        state = SchedulerState(
            word_id=word_id,
            state=CardState.new.value,
            reps=0,
            lapses=0,
            introduced_at=instant,
            algorithm=ALGORITHM_NAME,
            algorithm_version=self._version,
        )
        self.review(state, rating, reviewed_at=instant)
        return state

    def is_due(self, state: SchedulerState, *, at: dt.datetime | None = None) -> bool:
        if state.due is None:
            return True
        instant = (at or self._clock.now()).astimezone(dt.UTC)
        return state.due <= instant

    def retrievability(
        self, state: SchedulerState, *, at: dt.datetime | None = None
    ) -> float | None:
        """Estimated recall probability of a card at ``at`` (0..1), or None.

        Delegates to the FSRS card's forgetting curve. Returns ``None`` for a
        card with no serialized FSRS state (never truly reviewed), so callers
        can distinguish "no estimate" from "0% recall". This is a read-only
        estimate for analytics; it never feeds back into scheduling.
        """
        if not state.card_json:
            return None
        instant = (at or self._clock.now()).astimezone(dt.UTC)
        card = self._card_from_state(state)
        return float(card.get_retrievability(instant))
