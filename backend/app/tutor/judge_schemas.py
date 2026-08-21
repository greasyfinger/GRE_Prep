"""Evaluator (judge) output schema (M4-001).

The judge reads a learner's free-text *understanding* of one word plus the
curated definition(s) and returns a structured :class:`JudgeVerdict`. Two
invariants are enforced by the types themselves, mirroring the generation-tutor
schemas:

- **Labeled generated**: ``content_type`` is a fixed ``Literal["generated"]``, so
  a judge verdict can never be mistaken for a curated fact.
- **Explicit versions**: every verdict carries a :class:`JudgeMeta` with model,
  revision, quantization, and the judge prompt / schema / rubric versions, so an
  FSRS rating driven by a verdict is always traceable to the exact contract that
  produced it.

The ``grade`` maps 1:1 onto :class:`app.learning.models.Rating` (the FSRS grade).
That mapping is the whole point: the judge grade *is* the scheduler's rating
input, replacing learner self-scoring. See :func:`grade_to_rating`.
"""

from __future__ import annotations

import enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.learning.models import Rating

# Version identifiers, distinct from the generation-tutor versions. Bump when the
# judge prompt, schema, or rubric contract changes so an already-recorded grade
# stays attributable to the exact contract that produced it.
JUDGE_PROMPT_VERSION = "judge-prompt-1"
JUDGE_SCHEMA_VERSION = "judge-schema-1"
JUDGE_RUBRIC_VERSION = "judge-rubric-1"


class JudgeGrade(enum.StrEnum):
    """The judge's verdict grade. Maps 1:1 onto :class:`Rating` (FSRS)."""

    again = "again"
    hard = "hard"
    good = "good"
    easy = "easy"


# Single source of truth for the grade -> FSRS Rating mapping.
_GRADE_TO_RATING: dict[JudgeGrade, Rating] = {
    JudgeGrade.again: Rating.again,
    JudgeGrade.hard: Rating.hard,
    JudgeGrade.good: Rating.good,
    JudgeGrade.easy: Rating.easy,
}


def grade_to_rating(grade: JudgeGrade) -> Rating:
    """Convert a judge grade to the FSRS rating the scheduler consumes."""
    return _GRADE_TO_RATING[grade]


class JudgeMeta(BaseModel):
    """Provenance for a judge verdict (attributable, auditable)."""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1)
    model_revision: str = Field(min_length=1)
    quantization: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)
    schema_version: str = Field(min_length=1)
    rubric_version: str = Field(min_length=1)


class JudgeVerdictDraft(BaseModel):
    """The judge fields the MODEL produces (no server-owned provenance).

    Kept separate from :class:`JudgeVerdict` because ``meta`` and
    ``content_type`` are stamped by the server, never the model. Asking the
    model to fill ``meta`` makes ``with_structured_output`` demand a field the
    model rightly omits, so the model-facing schema excludes it. The service
    wraps a validated draft into a full :class:`JudgeVerdict`.
    """

    model_config = ConfigDict(extra="forbid")

    grade: JudgeGrade
    correction: str = Field(default="", max_length=1000)
    matched_points: list[str] = Field(default_factory=list, max_length=10)
    missed_points: list[str] = Field(default_factory=list, max_length=10)
    confidence: float = Field(ge=0.0, le=1.0)


class JudgeVerdict(BaseModel):
    """A structured grade of a learner's understanding of one word.

    ``grade`` drives FSRS. ``correction`` and ``missed_points`` feed the reactive
    tutor (M4-002b). ``matched_points`` / ``missed_points`` make the grade
    explainable to the learner. ``confidence`` is the judge's own certainty and
    is advisory only — it never changes the schedule.
    """

    model_config = ConfigDict(extra="forbid")

    content_type: Literal["generated"] = "generated"
    grade: JudgeGrade
    # A short, factual correction of any misconception, grounded ONLY in the
    # curated definition. Empty when the understanding was fully correct.
    correction: str = Field(default="", max_length=1000)
    # Key sense points the learner captured / missed, for explainability.
    matched_points: list[str] = Field(default_factory=list, max_length=10)
    missed_points: list[str] = Field(default_factory=list, max_length=10)
    confidence: float = Field(ge=0.0, le=1.0)
    meta: JudgeMeta

    @classmethod
    def from_draft(cls, draft: JudgeVerdictDraft, meta: JudgeMeta) -> JudgeVerdict:
        """Wrap a model-produced draft with server-owned provenance."""
        return cls(
            grade=draft.grade,
            correction=draft.correction,
            matched_points=list(draft.matched_points),
            missed_points=list(draft.missed_points),
            confidence=draft.confidence,
            meta=meta,
        )


def ungraded_meta(*, model: str, model_revision: str, quantization: str) -> JudgeMeta:
    """Build the meta stamp used for verdicts (server-owned, never model-owned)."""
    return JudgeMeta(
        model=model,
        model_revision=model_revision,
        quantization=quantization,
        prompt_version=JUDGE_PROMPT_VERSION,
        schema_version=JUDGE_SCHEMA_VERSION,
        rubric_version=JUDGE_RUBRIC_VERSION,
    )


class RemediationDraft(BaseModel):
    """The reactive-tutor fields the MODEL produces (no server-owned meta).

    The reactive tutor runs AFTER the judge and explains the *specific* gap the
    judge found. It is grounded in the curated definition + the judge's
    correction; it must not invent facts. Server stamps :class:`JudgeMeta`.
    """

    model_config = ConfigDict(extra="forbid")

    what_was_wrong: str = Field(max_length=1000)
    why: str = Field(min_length=1, max_length=1500)
    example: str = Field(min_length=1, max_length=500)
    memory_hook: str = Field(min_length=1, max_length=500)


class RemediationResponse(BaseModel):
    """A generated, labeled remediation targeted at the learner's gap."""

    model_config = ConfigDict(extra="forbid")

    content_type: Literal["generated"] = "generated"
    what_was_wrong: str = Field(default="", max_length=1000)
    why: str = Field(max_length=1500)
    example: str = Field(max_length=500)
    memory_hook: str = Field(max_length=500)
    meta: JudgeMeta

    @classmethod
    def from_draft(cls, draft: RemediationDraft, meta: JudgeMeta) -> RemediationResponse:
        """Wrap a model-produced remediation draft with server-owned provenance."""
        return cls(
            what_was_wrong=draft.what_was_wrong,
            why=draft.why,
            example=draft.example,
            memory_hook=draft.memory_hook,
            meta=meta,
        )
