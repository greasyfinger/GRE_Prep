"""API request/response schemas (Pydantic v2).

These are the contract surface serialized in OpenAPI. Curated/imported facts,
and (later) sourced enrichment and generated content, are kept distinguishable
by explicit fields rather than mixed free text.
"""

from __future__ import annotations

import datetime as dt
import enum

from pydantic import BaseModel, ConfigDict, Field

from app.learning.models import Rating
from app.learning.piles import Pile, Section
from app.learning.queue import QueueReason


class DefinitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    part_of_speech: str
    definition: str
    synonyms: list[str] = Field(default_factory=list)
    # Provenance for this curated fact.
    source_name: str
    license: str


class ExampleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    text: str
    source_name: str
    license: str


class EtymologyOut(BaseModel):
    """A sourced etymology with full attribution (CC BY-SA from Wiktionary)."""

    model_config = ConfigDict(from_attributes=True)

    part_of_speech: str | None = None
    lemma: str | None = None
    text: str
    # Attribution surfaced to the UI.
    source_name: str
    license: str
    license_url: str
    canonical_url: str


class PronunciationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ipa: str | None = None
    audio_url: str | None = None
    source_name: str
    license: str
    license_url: str


class RelationOut(BaseModel):
    """A sourced lexical relation with attribution (CC BY from OEWN)."""

    model_config = ConfigDict(from_attributes=True)

    kind: str
    target_lemma: str
    target_slug: str | None = None
    source_name: str
    license: str
    license_url: str
    canonical_url: str


class WordSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    word: str
    group_number: int
    is_active: bool


class WordDetail(WordSummary):
    normalized: str
    pronunciation_url: str | None = None
    definitions: list[DefinitionOut] = Field(default_factory=list)
    examples: list[ExampleOut] = Field(default_factory=list)
    etymologies: list[EtymologyOut] = Field(default_factory=list)
    pronunciations: list[PronunciationOut] = Field(default_factory=list)
    relations: list[RelationOut] = Field(default_factory=list)


class PileCountsOut(BaseModel):
    not_done: int
    revision: int
    done: int
    overdue: int
    total: int


class PileListOut(BaseModel):
    pile: Pile
    total: int
    items: list[WordSummary]


class SchedulerStateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    state: str
    due: dt.datetime | None = None
    reps: int
    lapses: int
    algorithm: str
    algorithm_version: str


class QueueItemOut(BaseModel):
    word_id: int
    slug: str
    reason: QueueReason
    due: dt.datetime | None = None


class QueueOut(BaseModel):
    items: list[QueueItemOut]


class SessionCreateRequest(BaseModel):
    kind: str = Field(pattern="^(learn|review)$")


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    started_at: dt.datetime


class RevealOut(BaseModel):
    """The revealed answer for a word during learn/review."""

    word: WordDetail
    scheduler_state: SchedulerStateOut | None = None


class ReviewSubmitRequest(BaseModel):
    word_id: int
    # The learner types what they think the word means (blind recall). The judge
    # grades this against the curated definition; the learner never self-scores.
    understanding_text: str = Field(min_length=1, max_length=4000)
    idempotency_key: str = Field(min_length=1, max_length=100)
    mode: str = Field(default="recall", max_length=30)
    session_id: int | None = None


class ReviewEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    word_id: int
    rating: int
    mode: str
    is_correct: bool | None
    reviewed_at: dt.datetime
    state_after: str | None


class ReviewSkipRequest(BaseModel):
    """Submit no answer during review (a self-declared blank).

    Applies the lowest FSRS rating (Again) without consulting the judge, so it
    works offline. Only valid for an already-introduced word.
    """

    word_id: int
    idempotency_key: str = Field(min_length=1, max_length=100)
    session_id: int | None = None


class ManualMoveRequest(BaseModel):
    """A learner-initiated pile move applied through FSRS.

    ``promote`` (Revision -> Done) applies Good; ``demote`` (Done -> Revision)
    applies Again. Only valid for an already-introduced word.
    """

    word_id: int
    direction: str = Field(pattern="^(promote|demote)$")
    idempotency_key: str = Field(min_length=1, max_length=100)


class JudgeVerdictOut(BaseModel):
    """The judge's grade of the learner's understanding (generated, labeled)."""

    grade: str
    correction: str
    matched_points: list[str] = Field(default_factory=list)
    missed_points: list[str] = Field(default_factory=list)
    confidence: float


class ReviewSubmitResponse(BaseModel):
    """The outcome of a judge-driven review.

    ``graded`` is False when the judge was unavailable: ``verdict``/``event`` are
    null and the schedule was left unchanged (the attempt is still recorded).
    """

    graded: bool
    attempt_id: int
    created: bool
    verdict: JudgeVerdictOut | None = None
    event: ReviewEventOut | None = None
    scheduler_state: SchedulerStateOut | None = None


class AttemptOverrideRequest(BaseModel):
    """A human correction of the judge grade for one attempt."""

    grade: Rating


class AttemptOverrideResponse(BaseModel):
    attempt_id: int
    effective_grade: int
    scheduler_state: SchedulerStateOut | None = None


class PlanStatusOut(BaseModel):
    """Study-plan schedule-drift status (analytics; read-only)."""

    today: dt.date
    start_date: dt.date
    target_date: dt.date | None = None
    total_words: int
    daily_target: int
    introduced_words: int
    elapsed_study_days: int
    expected_words: int
    remaining_words: int
    ahead_by_words: int
    drift_study_days: int
    days_since_activity: int | None = None
    inactive: bool
    projected_completion_date: dt.date | None = None
    required_daily_pace: float | None = None
    meets_target: bool | None = None
    pace: str
    status_label: str
    status_detail: str


class StudyPlanOut(BaseModel):
    """The configured study plan (settings), for the plan editor."""

    timezone: str
    study_days: list[int]
    daily_target: int
    daily_new_limit: int
    total_words: int
    start_date: dt.date | None = None
    target_date: dt.date | None = None
    # Leaderboard display name (editable). The owner token is NEVER exposed here.
    leaderboard_username: str | None = None


class StudyPlanUpdate(BaseModel):
    """Partial update of the study plan. Only provided fields change."""

    timezone: str | None = Field(default=None, max_length=64)
    study_days: list[int] | None = Field(default=None)
    daily_target: int | None = Field(default=None, ge=0, le=1000)
    daily_new_limit: int | None = Field(default=None, ge=0, le=1000)
    plan_start_date: dt.date | None = None
    target_date: dt.date | None = None
    clear_target_date: bool = False
    target_total_words: int | None = Field(default=None, ge=0)
    leaderboard_username: str | None = Field(default=None, max_length=64)


class AccuracyOut(BaseModel):
    total: int
    correct: int
    accuracy: float | None = None


class WeakWordOut(BaseModel):
    word_id: int
    slug: str
    word: str
    attempts: int
    incorrect: int
    lapses: int
    error_rate: float
    retrievability: float | None = None


class ConfusionPairOut(BaseModel):
    word_id: int
    slug: str
    other_word_id: int
    other_slug: str
    count: int


class DailyActivityOut(BaseModel):
    day: dt.date
    reviews: int
    correct: int
    introduced: int


class GroupCompletionOut(BaseModel):
    group_number: int
    total: int
    introduced: int
    done: int
    backlog: int = 0
    introduced_fraction: float


class LeaderboardSyncResponse(BaseModel):
    """Result of pushing the score snapshot to the remote leaderboard.

    ``ok=false`` covers a disabled leaderboard (no-op), a missing username, a
    failed push, or a name collision; ``detail`` is a human-readable status.
    ``name_taken`` is true when the chosen display name is owned by someone
    else — the UI prompts for a different name. The token is never included.
    """

    ok: bool
    detail: str
    name_taken: bool = False


class MetricsOut(BaseModel):
    """Progress and confidence analytics report (read-only)."""

    generated_at: dt.datetime
    active_words: int
    introduced_words: int
    total_reviews: int
    overall_accuracy: AccuracyOut
    recent_accuracy: AccuracyOut
    recent_window: int
    retention_estimate: float | None = None
    # Confidence bands mapped to counts (derived; not a scheduler input).
    confidence_distribution: dict[str, int]
    weak_words: list[WeakWordOut] = Field(default_factory=list)
    confusion_pairs: list[ConfusionPairOut] = Field(default_factory=list)
    daily_activity: list[DailyActivityOut] = Field(default_factory=list)
    group_completion: list[GroupCompletionOut] = Field(default_factory=list)


class MotivationCardOut(BaseModel):
    """A dashboard motivation card.

    ``kind`` distinguishes provenance so the UI can label it honestly:
    ``sourced`` carries an attribution (from a curated fact) and ``generated``
    is model-authored pedagogy. ``progress`` is a factual, first-party status
    line derived from the plan (neither sourced nor generated prose).
    """

    kind: str  # sourced | generated | progress
    headline: str
    body: str
    # Attribution (present for sourced cards).
    source_name: str | None = None
    license: str | None = None
    license_url: str | None = None
    canonical_url: str | None = None
    # Provenance for generated cards.
    generated: bool = False
    model_name: str | None = None


class SectionCountsOut(BaseModel):
    """Counts for the three user-facing sections (To Learn / Learned / Backlog)."""

    to_learn: int
    learned: int
    backlog: int
    total: int


class SectionListOut(BaseModel):
    """Paginated word list for one user-facing section."""

    section: Section
    total: int
    items: list[WordSummary]


class BacklogMoveRequest(BaseModel):
    """Move an introduced word into or out of the Backlog section.

    ``direction`` is ``to_backlog`` (Learned → Backlog) or
    ``to_learned`` (Backlog → Learned).  Only already-introduced words may be
    moved; a 409 is returned for never-introduced words.
    """

    word_id: int
    direction: str = Field(pattern="^(to_backlog|to_learned)$")


class BacklogMoveResponse(BaseModel):
    """Result of a backlog flag toggle.

    No FSRS rating is applied and no review event is recorded; only the
    ``in_backlog`` flag changes.  The full scheduler state is returned so the
    caller can update the UI in a single round-trip.
    """

    direction: str
    section: str  # current section after the move: 'backlog' or 'learned'
    scheduler_state: SchedulerStateOut


class TutorRequest(BaseModel):
    """A request for one tutor action on a word."""

    action: str = Field(pattern="^(explain|etymology|examples|compare|mnemonic|quiz)$")
    instruction: str = Field(default="", max_length=500)


class TutorResponseOut(BaseModel):
    """Tutor result envelope. ``available`` is False for any graceful fallback.

    ``response`` (when present) is a validated generated artifact whose
    ``content_type`` is always ``generated``.
    """

    action: str
    available: bool
    cached: bool = False
    response: dict[str, object] | None = None
    error: str | None = None


class IntuitionCheckRequest(BaseModel):
    """Request body for POST /study/intuition.

    ``word_id`` identifies the word being studied.  ``guess_text`` is the
    learner's free-text guess at the meaning — it is compared against the
    curated definition by the judge but **never** produces a grade or
    modifies any scheduler state.
    """

    word_id: int
    guess_text: str = Field(min_length=1, max_length=4000)


class IntuitionCheckResponse(BaseModel):
    """Response from POST /study/intuition (non-grading).

    ``available`` is False when the judge model is unavailable — the Learn
    flow must continue regardless (never an error).  When ``available`` is
    True, ``close`` indicates whether the guess was approximately correct
    and ``note`` carries a short plain-text explanation.  No schedule change
    is ever made by this endpoint.
    """

    available: bool
    close: bool | None = None
    note: str = ""


class MarkLearnedRequest(BaseModel):
    """Request body for POST /study/mark-learned.

    Moves a word from To Learn → Learned by creating its first FSRS schedule
    with a neutral ``Rating.good`` (not a recall grade).  ``idempotency_key``
    deduplicates retries; the same key for the same word is safe to resend.
    """

    word_id: int
    idempotency_key: str = Field(min_length=1, max_length=100)


class MarkLearnedResponse(BaseModel):
    """Response from POST /study/mark-learned.

    ``created`` is False for an idempotent replay (word was already introduced).
    ``event`` is the :class:`ReviewEventOut` that anchors the introduction in
    the audit trail.  ``scheduler_state`` reflects the word's FSRS state after
    the introduction (state will be ``learning`` or ``review``).
    """

    created: bool
    event: ReviewEventOut
    scheduler_state: SchedulerStateOut


class ChatMessage(BaseModel):
    """A single turn in a multi-turn tutor chat conversation."""

    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    """Request body for POST /tutor/{slug}/chat.

    ``messages`` is the running conversation (newest last).  The service caps
    history internally so the caller need not trim it.
    """

    messages: list[ChatMessage] = Field(min_length=1)


class ChatResponse(BaseModel):
    """Response from POST /tutor/{slug}/chat.

    ``available`` is False for any graceful fallback (model down, timeout,
    error).  ``reply`` is the assistant's plain-text response; it is an empty
    string when ``available`` is False.
    """

    available: bool
    reply: str = ""


# ---------------------------------------------------------------------------
# Practice Games schemas
# ---------------------------------------------------------------------------


class GameType(enum.StrEnum):
    """Which content type to use for a practice game."""

    definition = "definition"
    synonym = "synonym"
    both = "both"


class GameGroupOption(BaseModel):
    """Eligible learned-word counts for one catalog group."""

    group_number: int
    definition_count: int
    synonym_count: int
    eligible_count: int


class GameOptionsOut(BaseModel):
    """Response for GET /study/games/options."""

    groups: list[GameGroupOption]
    total_eligible: int


class QuizQuestionOut(BaseModel):
    """One multiple-choice question in a quiz round.

    ``answer_index`` is the index (0-3) into ``options`` of the correct
    answer. The client grades locally by comparing the chosen index.
    """

    word: str
    slug: str
    kind: str  # "definition" | "synonym"
    prompt: str
    options: list[str]
    answer_index: int
    group_number: int


class QuizRoundOut(BaseModel):
    """Response for GET /study/games/quiz."""

    questions: list[QuizQuestionOut]
    not_enough: bool
    needed: int
    available: int


class MatchingPairOut(BaseModel):
    """One word-meaning pair in a matching round."""

    word: str
    slug: str
    kind: str  # "definition" | "synonym"
    match_text: str
    group_number: int


class MatchingRoundOut(BaseModel):
    """Response for GET /study/games/matching."""

    pairs: list[MatchingPairOut]
    not_enough: bool
    needed: int
    available: int
