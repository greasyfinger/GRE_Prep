"""API request/response schemas (Pydantic v2).

These are the contract surface serialized in OpenAPI. Curated/imported facts,
and (later) sourced enrichment and generated content, are kept distinguishable
by explicit fields rather than mixed free text.
"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.learning.models import Rating
from app.learning.piles import Pile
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
    rating: Rating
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


class ReviewSubmitResponse(BaseModel):
    event: ReviewEventOut
    scheduler_state: SchedulerStateOut
    created: bool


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
