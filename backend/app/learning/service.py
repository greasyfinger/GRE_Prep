"""Study service: judge-driven grading + append-only review recording (M4-004).

This is the transactional seam the API calls into. Its one operation is
**submit_review**: the learner submits the *text of their understanding* of a
word (never a self-chosen rating). The service:

1. Asks the injected :class:`~app.tutor.judge_service.JudgeService` to grade the
   understanding against the curated definition.
2. If graded, converts the verdict grade (or a human override, later) to an FSRS
   :class:`~app.learning.models.Rating`, applies it via the FSRS adapter, and
   appends exactly one :class:`ReviewEvent`.
3. Records an append-only :class:`UnderstandingAttempt` linked to that event.

If the judge is unavailable it does **not** fabricate a grade: it records an
*ungraded* attempt and leaves the schedule unchanged (the UI shows "needs
grading later"). The FSRS adapter still owns all scheduling math; the judge only
supplies the rating input that the learner used to supply. The whole thing is
idempotent by ``idempotency_key``.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.catalog.models import Word
from app.learning.clock import Clock, SystemClock
from app.learning.models import (
    CardState,
    Rating,
    ReviewEvent,
    SchedulerState,
    StudySession,
    UnderstandingAttempt,
)
from app.learning.scheduler import FsrsSchedulerAdapter
from app.tutor.judge_schemas import JudgeVerdict, grade_to_rating
from app.tutor.judge_service import JudgeService

# Review-event ``mode`` markers. ``recall``/``learn`` are judge-graded typed
# understandings. ``skip`` and the manual-move modes are learner-initiated FSRS
# ratings with no judge/understanding text, kept distinct so analytics and the
# audit trail never mistake them for a graded understanding.
MODE_SKIP = "skip"
MODE_MANUAL_PROMOTE = "manual_promote"
MODE_MANUAL_DEMOTE = "manual_demote"
# Backlog flag moves: NOT a recall event, NO FSRS rating applied.
# Distinct from promote/demote (which DO apply an FSRS rating) so analytics
# and audit trails never confuse a manual backlog move with a graded review.
MODE_BACKLOG_MOVE = "backlog_move"
MODE_BACKLOG_RETURN = "backlog_return"
# Mark-learned: first FSRS schedule created without a judge grade, using a
# neutral Good rating.  Distinct from all judge-driven modes so analytics can
# identify words introduced via the Learn flow rather than a graded review.
MODE_MARK_LEARNED = "mark_learned"
# Text stored on the append-only attempt for a self-declared blank.
SKIP_UNDERSTANDING_TEXT = "(skipped — no answer)"


class WordNotFoundError(LookupError):
    pass


class InactiveWordError(ValueError):
    pass


class WordNotIntroducedError(ValueError):
    """Raised when a recall-based action targets a never-introduced word.

    FSRS ratings are *recall grades*: they only mean something for a word the
    learner has actually been taught. A word still in the Not Done pile (no
    scheduler state, or state ``new``) has no recall to grade, so it cannot be
    reviewed, skipped, or manually moved into a learned/revision state — it must
    go through Learn first.
    """


class SessionNotFoundError(LookupError):
    """Raised when a review references a study session that does not exist."""


class IdempotencyConflictError(ValueError):
    """Raised when an idempotency key is reused for a different word.

    An idempotency key deduplicates retries of a *single* submission, so the
    same key resurfacing for a different word is a client mistake, not a replay.
    """


@dataclass(frozen=True)
class GradedReview:
    """The result of a judge-driven review submission.

    ``attempt`` is always recorded (append-only). When ``graded`` is True,
    ``event``/``state`` reflect the FSRS change the judge grade drove and
    ``verdict`` carries the judge's grade + correction. When ``graded`` is False
    (judge unavailable), the schedule was left unchanged and ``event`` is None.
    ``created`` is False for an idempotent replay.
    """

    graded: bool
    attempt: UnderstandingAttempt
    created: bool
    verdict: JudgeVerdict | None = None
    event: ReviewEvent | None = None
    state: SchedulerState | None = None


@dataclass(frozen=True)
class BacklogMoveResult:
    """The result of a manual backlog flag change.

    Unlike :class:`GradedReview`, no FSRS rating is applied and no
    :class:`ReviewEvent`/:class:`UnderstandingAttempt` is created.  The FSRS
    schedule is left completely intact; only the ``in_backlog`` flag changes.

    ``direction`` is ``"to_backlog"`` or ``"to_learned"``.
    ``state`` is the updated :class:`SchedulerState`.
    """

    direction: str
    state: SchedulerState


@dataclass(frozen=True)
class IntuitionCheckResult:
    """The result of a non-grading intuition check during the Learn flow.

    ``available`` is False when the judge model is unavailable (never an
    error — the Learn flow must continue regardless).  When available is
    True, ``close`` indicates whether the learner's guess was approximately
    correct, and ``note`` carries a short plain-text explanation.  No
    SchedulerState, ReviewEvent, or UnderstandingAttempt is created.
    """

    available: bool
    close: bool | None = None
    note: str = ""


@dataclass(frozen=True)
class MarkLearnedResult:
    """The result of marking a word as learned from the Learn flow.

    Creates the word's first FSRS schedule using a neutral ``Rating.good``
    (the learner has studied the word, not graded a recall).  Only valid for
    a not-yet-introduced word; if already introduced, the call is a no-op
    that returns the existing state (``created=False``).
    """

    created: bool
    event: ReviewEvent
    state: SchedulerState


class StudyService:
    def __init__(
        self,
        session: Session,
        clock: Clock | None = None,
        *,
        judge: JudgeService | None = None,
    ) -> None:
        self._session = session
        self._clock = clock or SystemClock()
        self._scheduler = FsrsSchedulerAdapter(clock=self._clock)
        # When no judge is injected, every attempt is recorded ungraded and the
        # schedule is never changed (safe default; the API wires a real judge).
        self._judge = judge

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
        understanding_text: str,
        idempotency_key: str,
        mode: str = "recall",
        session_id: int | None = None,
        reviewed_at: dt.datetime | None = None,
    ) -> GradedReview:
        """Grade a typed understanding and record it (idempotent).

        A repeated ``idempotency_key`` for the same word returns the original
        attempt/event without re-grading or re-applying the schedule change.
        """
        existing_attempt = self._session.scalars(
            select(UnderstandingAttempt).where(
                UnderstandingAttempt.idempotency_key == idempotency_key
            )
        ).one_or_none()
        if existing_attempt is not None:
            return self._replay(existing_attempt, word_id)

        word = self._session.get(Word, word_id)
        if word is None:
            raise WordNotFoundError(f"word {word_id} not found")
        if not word.is_active:
            raise InactiveWordError(f"word {word_id} is inactive")
        if session_id is not None and self._session.get(StudySession, session_id) is None:
            raise SessionNotFoundError(f"study session {session_id} not found")

        # Review grades a word already learned. A never-introduced word (no
        # state, or state ``new``) has no recall to grade, so only the ``learn``
        # first-contact path may create its first schedule; a ``recall`` review
        # of such a word is rejected (it must go through Learn first).
        if mode != "learn":
            state = self.get_state(word_id)
            if state is None or state.state == CardState.new.value:
                raise WordNotIntroducedError(
                    f"word {word_id} has not been introduced; learn it before reviewing"
                )

        instant = (reviewed_at or self._now()).astimezone(dt.UTC)

        verdict: JudgeVerdict | None = None
        if self._judge is not None:
            outcome = self._judge.grade(word_id=word_id, understanding=understanding_text)
            if outcome.graded:
                verdict = outcome.verdict

        if verdict is None:
            # Ungraded: record the attempt, change NO schedule.
            return self._record_ungraded(
                word_id=word_id,
                understanding_text=understanding_text,
                idempotency_key=idempotency_key,
                session_id=session_id,
                instant=instant,
            )

        return self._record_graded(
            word_id=word_id,
            understanding_text=understanding_text,
            idempotency_key=idempotency_key,
            mode=mode,
            session_id=session_id,
            instant=instant,
            verdict=verdict,
        )

    def _require_introduced_state(self, word_id: int) -> SchedulerState:
        """Return the scheduler state of an introduced word, or raise.

        A recall-based action (review-with-rating, skip, manual move) is only
        valid for a word that has actually been learned. A word with no state,
        or one still marked ``new``, has no recall to grade.
        """
        word = self._session.get(Word, word_id)
        if word is None:
            raise WordNotFoundError(f"word {word_id} not found")
        if not word.is_active:
            raise InactiveWordError(f"word {word_id} is inactive")
        state = self.get_state(word_id)
        if state is None or state.state == CardState.new.value:
            raise WordNotIntroducedError(
                f"word {word_id} has not been introduced; learn it before this action"
            )
        return state

    def skip_review(
        self,
        *,
        word_id: int,
        idempotency_key: str,
        session_id: int | None = None,
        reviewed_at: dt.datetime | None = None,
    ) -> GradedReview:
        """Record a self-declared blank during review as the lowest FSRS rating.

        The learner is looking at the word and declaring they cannot recall it —
        a genuine lapse — so this applies ``Rating.again`` directly through the
        FSRS adapter. No judge is consulted (there is nothing to grade), so it
        works even when the model/network is unavailable. The append-only
        attempt is marked ``skipped`` and the review event carries the
        :data:`MODE_SKIP` marker. Idempotent by ``idempotency_key``.

        Only valid for an already-introduced word (see
        :meth:`_require_introduced_state`).
        """
        existing_attempt = self._session.scalars(
            select(UnderstandingAttempt).where(
                UnderstandingAttempt.idempotency_key == idempotency_key
            )
        ).one_or_none()
        if existing_attempt is not None:
            return self._replay(existing_attempt, word_id)

        state = self._require_introduced_state(word_id)
        if session_id is not None and self._session.get(StudySession, session_id) is None:
            raise SessionNotFoundError(f"study session {session_id} not found")
        instant = (reviewed_at or self._now()).astimezone(dt.UTC)
        return self._apply_rating_event(
            word_id=word_id,
            state=state,
            rating=Rating.again,
            mode=MODE_SKIP,
            idempotency_key=idempotency_key,
            session_id=session_id,
            instant=instant,
            understanding_text=SKIP_UNDERSTANDING_TEXT,
            skipped=True,
        )

    def manual_move(
        self,
        *,
        word_id: int,
        direction: str,
        idempotency_key: str,
        reviewed_at: dt.datetime | None = None,
    ) -> GradedReview:
        """Apply a learner-initiated pile move through the FSRS scheduler.

        Piles are derived views over scheduler state, so a manual move must
        change the underlying schedule via a real FSRS rating — it is not a
        direct state poke:

        - ``direction="promote"`` (Revision -> Done): the learner asserts they
          know the word. Applies ``Rating.good`` (a normal successful recall),
          which pushes the due date out so the card lands in Done.
        - ``direction="demote"`` (Done -> Revision): the learner says they do
          not actually remember it. Applies ``Rating.again`` (a lapse), which
          makes the card due/relearning so it lands in Revision.

        Only valid for an already-introduced word; a never-learned word cannot
        be graded and must go through Learn first. Recorded as an append-only
        event with a manual mode marker (no judge, no understanding text) so it
        is never mistaken for a graded review. Idempotent by ``idempotency_key``.
        """
        if direction == "promote":
            rating, mode = Rating.good, MODE_MANUAL_PROMOTE
        elif direction == "demote":
            rating, mode = Rating.again, MODE_MANUAL_DEMOTE
        else:
            raise ValueError(f"unknown manual-move direction {direction!r}")

        existing_attempt = self._session.scalars(
            select(UnderstandingAttempt).where(
                UnderstandingAttempt.idempotency_key == idempotency_key
            )
        ).one_or_none()
        if existing_attempt is not None:
            return self._replay(existing_attempt, word_id)

        state = self._require_introduced_state(word_id)
        instant = (reviewed_at or self._now()).astimezone(dt.UTC)
        return self._apply_rating_event(
            word_id=word_id,
            state=state,
            rating=rating,
            mode=mode,
            idempotency_key=idempotency_key,
            session_id=None,
            instant=instant,
            understanding_text=f"(manual {direction})",
            skipped=False,
        )

    def move_to_backlog(self, *, word_id: int) -> BacklogMoveResult:
        """Move an introduced word to the Backlog section.

        This is a **manual-only flag toggle**: it sets ``in_backlog = True`` on
        the word's :class:`SchedulerState` without touching any FSRS fields.
        The word's schedule is kept completely intact so it remains on track
        once returned to Learned.  A backlogged word will no longer appear in
        the review queue (see ``queue.py``).

        Guard: only an already-introduced word (scheduler state exists and
        ``state != 'new'``) may be moved to Backlog.  A word still in To Learn
        has no place in Backlog — call :meth:`submit_review` with mode ``learn``
        first to introduce it.

        Idempotent: calling again on an already-backlogged word is harmless.
        """
        state = self._require_introduced_state(word_id)
        state.in_backlog = True
        self._session.flush()
        return BacklogMoveResult(direction="to_backlog", state=state)

    def return_to_learned(self, *, word_id: int) -> BacklogMoveResult:
        """Return a backlogged word to the Learned (review cycle) section.

        Clears ``in_backlog`` on the word's :class:`SchedulerState` without
        modifying any FSRS fields.  The word re-enters the review queue on its
        existing schedule.

        Guard: same as :meth:`move_to_backlog` — only introduced words have a
        backlog flag to clear.

        Idempotent: calling again on a word already in Learned is harmless.
        """
        state = self._require_introduced_state(word_id)
        state.in_backlog = False
        self._session.flush()
        return BacklogMoveResult(direction="to_learned", state=state)

    def intuition_check(
        self,
        *,
        word_id: int,
        guess_text: str,
    ) -> IntuitionCheckResult:
        """Check the learner's intuitive guess for a word — non-grading.

        Calls the injected :class:`~app.tutor.judge_service.JudgeService` to
        compare the learner's guess against the curated definition and returns
        a plain verdict (close/not close + note).  This is INTENTIONALLY
        non-grading: **no** :class:`SchedulerState`, :class:`ReviewEvent`, or
        :class:`UnderstandingAttempt` is created, and no FSRS rating is ever
        applied.

        When the judge is unavailable (``self._judge is None``, or the model
        call fails), returns ``available=False`` — the Learn flow must never
        be blocked by judge unavailability.
        """
        # Always validate the word exists, regardless of judge availability,
        # so the caller gets a clean 404 for unknown words.
        word = self._session.get(Word, word_id)
        if word is None:
            raise WordNotFoundError(f"word {word_id} not found")
        if not word.is_active:
            raise InactiveWordError(f"word {word_id} is inactive")

        if self._judge is None:
            return IntuitionCheckResult(available=False, note="Judge not configured.")

        try:
            result = self._judge.grade(word_id=word_id, understanding=guess_text)
        except Exception:  # any unexpected failure -> graceful offline response
            return IntuitionCheckResult(available=False, note="Judge unavailable.")

        if not result.graded or result.verdict is None:
            return IntuitionCheckResult(available=False, note=result.error or "Judge unavailable.")

        verdict = result.verdict
        # Map judge grade to a binary close/not-close signal for the learner.
        # "again" = clearly wrong; anything else (hard/good/easy) = reasonably close.
        from app.tutor.judge_schemas import JudgeGrade

        close = verdict.grade is not JudgeGrade.again
        # Build a short human-readable note from the verdict.
        if close:
            note = verdict.correction or "Your intuition is on the right track."
        else:
            note = verdict.correction or "Not quite — take a look at the definition."
        return IntuitionCheckResult(available=True, close=close, note=note)

    def mark_learned(
        self,
        *,
        word_id: int,
        idempotency_key: str,
        marked_at: dt.datetime | None = None,
    ) -> MarkLearnedResult:
        """Introduce a word from To Learn → Learned without a judge grade.

        Creates the word's **first** FSRS schedule using a neutral
        ``Rating.good`` (the learner has studied the word; this is not a
        recall grade).  Records exactly one :class:`ReviewEvent` with mode
        :data:`MODE_MARK_LEARNED` and one :class:`UnderstandingAttempt` (no
        judge provenance) so the event is fully auditable.

        Guard: if the word is already introduced (state exists and is not
        ``new``), the call is a no-op and returns the existing state with
        ``created=False``.  This makes the endpoint safe to call twice.

        The ``idempotency_key`` deduplicates network retries: a repeated key
        for the same word returns the original event/state without re-scheduling.
        """
        # Fast idempotency: replay if we already processed this key.
        existing_event = self._session.scalars(
            select(ReviewEvent).where(ReviewEvent.idempotency_key == idempotency_key)
        ).one_or_none()
        if existing_event is not None:
            state = self.get_state(word_id)
            assert state is not None, "ReviewEvent exists but SchedulerState is missing"
            return MarkLearnedResult(created=False, event=existing_event, state=state)

        word = self._session.get(Word, word_id)
        if word is None:
            raise WordNotFoundError(f"word {word_id} not found")
        if not word.is_active:
            raise InactiveWordError(f"word {word_id} is inactive")

        instant = (marked_at or self._now()).astimezone(dt.UTC)

        # Guard: already introduced → idempotent no-op (return current state).
        existing_state = self.get_state(word_id)
        if existing_state is not None and existing_state.state != CardState.new.value:
            # Already in the Learned section — build a synthetic event to
            # satisfy the return type; don't create a new ReviewEvent.
            # Instead, we look for any existing mark_learned event for this word.
            existing_ml_event = self._session.scalars(
                select(ReviewEvent).where(
                    ReviewEvent.word_id == word_id,
                    ReviewEvent.mode == MODE_MARK_LEARNED,
                )
            ).first()
            if existing_ml_event is not None:
                return MarkLearnedResult(
                    created=False, event=existing_ml_event, state=existing_state
                )
            # Already introduced via another path (e.g. submit_review mode=learn).
            # We still return a no-op: pick the first ReviewEvent for this word.
            first_event = self._session.scalars(
                select(ReviewEvent).where(ReviewEvent.word_id == word_id)
            ).first()
            if first_event is not None:
                return MarkLearnedResult(created=False, event=first_event, state=existing_state)
            # Extremely unlikely: state exists but no event — create state anyway.
            # Fall through to the introduction path below (creates the event).

        # Introduce the word: create SchedulerState + first FSRS schedule.
        state = self._scheduler.introduce(word_id=word_id, rating=Rating.good, reviewed_at=instant)
        self._session.add(state)
        self._session.flush()  # assign state.id

        event = ReviewEvent(
            word_id=word_id,
            scheduler_state_id=state.id,
            idempotency_key=idempotency_key,
            rating=int(Rating.good),
            mode=MODE_MARK_LEARNED,
            is_correct=True,
            reviewed_at=instant,
            state_before=None,  # was new/uninitiated
            state_after=state.state,
            due_before=None,
            due_after=state.due,
        )
        self._session.add(event)
        attempt = UnderstandingAttempt(
            word_id=word_id,
            idempotency_key=idempotency_key,
            understanding_text="(mark as learned — no judge grade)",
            judge_grade=int(Rating.good),
            graded=False,
            skipped=False,
            correction="",
            reviewed_at=instant,
        )
        self._session.add(attempt)
        try:
            self._session.flush()
        except IntegrityError:
            self._session.rollback()
            # Race: another request already committed with this idempotency key.
            winner = self._session.scalars(
                select(ReviewEvent).where(ReviewEvent.idempotency_key == idempotency_key)
            ).one_or_none()
            if winner is None:
                raise
            w_state = self.get_state(word_id)
            assert w_state is not None
            return MarkLearnedResult(created=False, event=winner, state=w_state)
        attempt.review_event_id = event.id
        self._session.flush()
        return MarkLearnedResult(created=True, event=event, state=state)

    def _apply_rating_event(
        self,
        *,
        word_id: int,
        state: SchedulerState,
        rating: Rating,
        mode: str,
        idempotency_key: str,
        session_id: int | None,
        instant: dt.datetime,
        understanding_text: str,
        skipped: bool,
    ) -> GradedReview:
        """Apply a learner-initiated (non-judge) rating and append one event.

        Shared by :meth:`skip_review` and :meth:`manual_move`. The FSRS adapter
        owns the scheduling math; this records the transition as an append-only
        :class:`ReviewEvent` plus an :class:`UnderstandingAttempt` with no judge
        provenance. The attempt's ``judge_grade`` stores the applied FSRS rating
        so history/analytics can see the schedule-driving grade, while
        ``graded`` stays False because no judge produced it.
        """
        state_before = state.state
        due_before = state.due
        review_outcome = self._scheduler.review(state, rating, reviewed_at=instant)
        self._session.flush()

        event = ReviewEvent(
            word_id=word_id,
            scheduler_state_id=state.id,
            session_id=session_id,
            idempotency_key=idempotency_key,
            rating=int(rating),
            mode=mode,
            is_correct=review_outcome.is_correct,
            reviewed_at=instant,
            state_before=state_before,
            state_after=review_outcome.state.value,
            due_before=due_before,
            due_after=review_outcome.due,
        )
        self._session.add(event)
        attempt = UnderstandingAttempt(
            word_id=word_id,
            session_id=session_id,
            idempotency_key=idempotency_key,
            understanding_text=understanding_text,
            judge_grade=int(rating),
            graded=False,
            skipped=skipped,
            correction="",
            reviewed_at=instant,
        )
        self._session.add(attempt)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            winner = self._session.scalars(
                select(UnderstandingAttempt).where(
                    UnderstandingAttempt.idempotency_key == idempotency_key
                )
            ).one_or_none()
            if winner is None:
                raise
            return self._replay(winner, word_id, error=exc)
        attempt.review_event_id = event.id
        self._session.flush()
        return GradedReview(
            graded=False,
            attempt=attempt,
            created=True,
            verdict=None,
            event=event,
            state=state,
        )

    def _record_graded(
        self,
        *,
        word_id: int,
        understanding_text: str,
        idempotency_key: str,
        mode: str,
        session_id: int | None,
        instant: dt.datetime,
        verdict: JudgeVerdict,
    ) -> GradedReview:
        rating = grade_to_rating(verdict.grade)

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
        review_outcome = self._scheduler.review(state, rating, reviewed_at=instant)
        self._session.flush()

        event = ReviewEvent(
            word_id=word_id,
            scheduler_state_id=state.id,
            session_id=session_id,
            idempotency_key=idempotency_key,
            rating=int(rating),
            mode=mode,
            is_correct=review_outcome.is_correct,
            reviewed_at=instant,
            state_before=None if is_new else state_before,
            state_after=review_outcome.state.value,
            due_before=due_before,
            due_after=review_outcome.due,
        )
        self._session.add(event)
        attempt = self._build_attempt(
            word_id=word_id,
            understanding_text=understanding_text,
            idempotency_key=idempotency_key,
            session_id=session_id,
            instant=instant,
            verdict=verdict,
            grade=rating,
        )
        self._session.add(attempt)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            winner = self._session.scalars(
                select(UnderstandingAttempt).where(
                    UnderstandingAttempt.idempotency_key == idempotency_key
                )
            ).one_or_none()
            if winner is None:
                raise
            return self._replay(winner, word_id, error=exc)
        attempt.review_event_id = event.id
        self._session.flush()
        return GradedReview(
            graded=True,
            attempt=attempt,
            created=True,
            verdict=verdict,
            event=event,
            state=state,
        )

    def _record_ungraded(
        self,
        *,
        word_id: int,
        understanding_text: str,
        idempotency_key: str,
        session_id: int | None,
        instant: dt.datetime,
    ) -> GradedReview:
        attempt = self._build_attempt(
            word_id=word_id,
            understanding_text=understanding_text,
            idempotency_key=idempotency_key,
            session_id=session_id,
            instant=instant,
            verdict=None,
            grade=None,
        )
        self._session.add(attempt)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            winner = self._session.scalars(
                select(UnderstandingAttempt).where(
                    UnderstandingAttempt.idempotency_key == idempotency_key
                )
            ).one_or_none()
            if winner is None:
                raise
            return self._replay(winner, word_id, error=exc)
        return GradedReview(
            graded=False, attempt=attempt, created=True, state=self.get_state(word_id)
        )

    def _build_attempt(
        self,
        *,
        word_id: int,
        understanding_text: str,
        idempotency_key: str,
        session_id: int | None,
        instant: dt.datetime,
        verdict: JudgeVerdict | None,
        grade: Rating | None,
    ) -> UnderstandingAttempt:
        return UnderstandingAttempt(
            word_id=word_id,
            session_id=session_id,
            idempotency_key=idempotency_key,
            understanding_text=understanding_text,
            judge_grade=int(grade) if grade is not None else None,
            graded=verdict is not None,
            correction=verdict.correction if verdict else "",
            matched_points=json.dumps(verdict.matched_points) if verdict else None,
            missed_points=json.dumps(verdict.missed_points) if verdict else None,
            confidence=verdict.confidence if verdict else None,
            judge_model=verdict.meta.model if verdict else None,
            judge_prompt_version=verdict.meta.prompt_version if verdict else None,
            judge_schema_version=verdict.meta.schema_version if verdict else None,
            judge_rubric_version=verdict.meta.rubric_version if verdict else None,
            reviewed_at=instant,
        )

    def override_grade(
        self, *, attempt_id: int, grade: Rating
    ) -> tuple[UnderstandingAttempt, SchedulerState | None]:
        """Apply a human correction of the judge grade for one attempt.

        Sets ``human_override_grade`` (the authoritative grade) and re-applies
        that rating to the word's scheduler state so the schedule reflects the
        corrected grade. The original ``judge_grade`` is preserved for audit; the
        attempt row is the one place a human correction is allowed to mutate.
        """
        attempt = self._session.get(UnderstandingAttempt, attempt_id)
        if attempt is None:
            raise WordNotFoundError(f"attempt {attempt_id} not found")
        attempt.human_override_grade = int(grade)
        state = self.get_state(attempt.word_id)
        if state is not None:
            # Re-apply the corrected rating to the current card at now(), so the
            # schedule reflects the human's authoritative grade.
            self._scheduler.review(state, grade, reviewed_at=self._now())
            if attempt.review_event_id is not None:
                event = self._session.get(ReviewEvent, attempt.review_event_id)
                if event is not None:
                    event.rating = int(grade)
                    event.state_after = state.state
                    event.due_after = state.due
        self._session.flush()
        return attempt, state

    def _replay(
        self, attempt: UnderstandingAttempt, word_id: int, *, error: Exception | None = None
    ) -> GradedReview:
        """Return an existing attempt as an idempotent replay for ``word_id``."""
        if attempt.word_id != word_id:
            raise IdempotencyConflictError(
                f"idempotency key already used for word {attempt.word_id}, "
                f"cannot reuse for word {word_id}"
            ) from error
        event = (
            self._session.get(ReviewEvent, attempt.review_event_id)
            if attempt.review_event_id is not None
            else None
        )
        return GradedReview(
            graded=attempt.graded,
            attempt=attempt,
            created=False,
            event=event,
            state=self.get_state(word_id),
        )
