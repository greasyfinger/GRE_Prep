"""Structured tutor output schemas (P4-004).

Every tutor artifact is validated against one of these Pydantic models before
it reaches the learner. Two invariants are enforced by the types themselves:

- **Labeled generated**: ``content_type`` is a fixed ``Literal["generated"]`` on
  every response, so generated pedagogy can never be mistaken for a curated or
  sourced fact.
- **Explicit versions**: each response carries a :class:`GenerationMeta` with
  model, revision, quantization, prompt version, and schema version, plus the
  source content hashes it was grounded on and any citations.

The bounded graph (P4-005) forces the model to emit one of these shapes and
repairs/rejects anything else.
"""

from __future__ import annotations

import enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Version identifiers. Bump when the prompt or schema contract changes so old
# generated content remains attributable to the exact contract that made it.
PROMPT_VERSION = "tutor-prompt-1"
SCHEMA_VERSION = "tutor-schema-1"


class TutorAction(enum.StrEnum):
    """The learner-selectable tutor actions (docs/PRODUCT.md -> Tutor)."""

    explain = "explain"
    etymology = "etymology"
    examples = "examples"
    compare = "compare"
    mnemonic = "mnemonic"
    quiz = "quiz"


class Citation(BaseModel):
    """A citation back to a sourced fact the answer relied on."""

    model_config = ConfigDict(extra="forbid")

    source_name: str = Field(min_length=1)
    canonical_url: str = Field(min_length=1)
    license: str = Field(min_length=1)
    content_hash: str | None = None


class GenerationMeta(BaseModel):
    """Provenance for a generated artifact (docs/ARCHITECTURE.md -> Generated)."""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1)
    model_revision: str = Field(min_length=1)
    quantization: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)
    schema_version: str = Field(min_length=1)
    # Content hashes of the sourced facts this artifact was grounded on.
    source_hashes: list[str] = Field(default_factory=list)


class _GeneratedBase(BaseModel):
    """Base for every tutor response: fixed generated label + meta + citations."""

    model_config = ConfigDict(extra="forbid")

    content_type: Literal["generated"] = "generated"
    meta: GenerationMeta
    citations: list[Citation] = Field(default_factory=list)


class ExplanationResponse(_GeneratedBase):
    explanation: str = Field(min_length=1, max_length=2000)


class EtymologyExplanationResponse(_GeneratedBase):
    """A plain-language retelling of the *sourced* etymology.

    ``based_on`` is the sourced etymology text the model was given; the model
    must not invent etymology (enforced by prompt + tool grounding in P4-005).
    """

    explanation: str = Field(min_length=1, max_length=2000)
    based_on: str | None = None


class ExamplesResponse(_GeneratedBase):
    examples: list[str] = Field(min_length=1, max_length=5)


class ComparisonResponse(_GeneratedBase):
    other_word: str = Field(min_length=1)
    distinction: str = Field(min_length=1, max_length=2000)


class MnemonicResponse(_GeneratedBase):
    mnemonic: str = Field(min_length=1, max_length=1000)
    rationale: str = Field(min_length=1, max_length=1000)


class QuizResponse(_GeneratedBase):
    question: str = Field(min_length=1, max_length=1000)
    options: list[str] = Field(min_length=2, max_length=6)
    answer_index: int = Field(ge=0)

    @model_validator(mode="after")
    def _answer_in_range(self) -> QuizResponse:
        if self.answer_index >= len(self.options):
            raise ValueError("answer_index must point at an existing option")
        return self


_ACTION_MODELS: dict[TutorAction, type[_GeneratedBase]] = {
    TutorAction.explain: ExplanationResponse,
    TutorAction.etymology: EtymologyExplanationResponse,
    TutorAction.examples: ExamplesResponse,
    TutorAction.compare: ComparisonResponse,
    TutorAction.mnemonic: MnemonicResponse,
    TutorAction.quiz: QuizResponse,
}


def tutor_response_model(action: TutorAction) -> type[_GeneratedBase]:
    """Return the structured-response model for a tutor action."""
    return _ACTION_MODELS[action]
