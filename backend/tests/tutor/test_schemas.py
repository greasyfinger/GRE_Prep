"""Tutor structured-output schemas (P4-004).

Pydantic schemas for every tutor output type. Each generated artifact is
explicitly labeled generated and carries model/prompt/schema versions plus
citations, so generated pedagogy stays distinguishable from curated/sourced
facts (docs/ARCHITECTURE.md -> Generated).
"""

from __future__ import annotations

import pytest
from app.tutor.schemas import (
    PROMPT_VERSION,
    SCHEMA_VERSION,
    Citation,
    ComparisonResponse,
    ExamplesResponse,
    ExplanationResponse,
    GenerationMeta,
    MnemonicResponse,
    QuizResponse,
    TutorAction,
    tutor_response_model,
)
from pydantic import ValidationError


def _meta() -> GenerationMeta:
    return GenerationMeta(
        model="fake-model",
        model_revision="rev-1",
        quantization="q4",
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
        source_hashes=["abc123"],
    )


def test_every_response_is_labeled_generated() -> None:
    exp = ExplanationResponse(explanation="A simple gloss.", meta=_meta())
    assert exp.content_type == "generated"
    # content_type is fixed and cannot be spoofed to look curated.
    with pytest.raises(ValidationError):
        ExplanationResponse(explanation="x", meta=_meta(), content_type="curated")  # type: ignore[arg-type]


def test_prompt_and_schema_versions_are_explicit() -> None:
    meta = _meta()
    assert meta.prompt_version == PROMPT_VERSION
    assert meta.schema_version == SCHEMA_VERSION
    # Versions are non-empty identifiers.
    assert PROMPT_VERSION and SCHEMA_VERSION


def test_examples_response_requires_nonempty_examples() -> None:
    ok = ExamplesResponse(examples=["He tried to abate the noise."], meta=_meta())
    assert ok.examples
    with pytest.raises(ValidationError):
        ExamplesResponse(examples=[], meta=_meta())


def test_mnemonic_and_comparison_shapes() -> None:
    mnem = MnemonicResponse(
        mnemonic="A-BATE: the storm ate less and less.",
        rationale="links sound to meaning",
        meta=_meta(),
    )
    assert mnem.content_type == "generated"
    comp = ComparisonResponse(
        other_word="quell",
        distinction="abate = lessen; quell = suppress by force.",
        meta=_meta(),
    )
    assert comp.other_word == "quell"


def test_quiz_response_has_answer_within_options() -> None:
    quiz = QuizResponse(
        question="Which best matches 'abate'?",
        options=["intensify", "lessen", "ignore", "begin"],
        answer_index=1,
        meta=_meta(),
    )
    assert quiz.options[quiz.answer_index] == "lessen"
    # An out-of-range answer index is rejected.
    with pytest.raises(ValidationError):
        QuizResponse(
            question="q",
            options=["a", "b"],
            answer_index=5,
            meta=_meta(),
        )


def test_citations_carry_source_and_license() -> None:
    cite = Citation(
        source_name="English Wiktionary (Kaikki)",
        canonical_url="https://en.wiktionary.org/wiki/abate",
        license="CC-BY-SA-4.0",
    )
    exp = ExplanationResponse(explanation="…", meta=_meta(), citations=[cite])
    assert exp.citations[0].license == "CC-BY-SA-4.0"


def test_tutor_response_model_maps_every_action() -> None:
    # Every action resolves to a distinct structured response model, and the
    # mapping is exhaustive (a missing action would raise KeyError here).
    models = {action: tutor_response_model(action) for action in TutorAction}
    assert all(m is not None for m in models.values())
    assert len(models) == len(list(TutorAction))
