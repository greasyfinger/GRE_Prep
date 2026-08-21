"""Judge/evaluator schema + grade-mapping tests (M4-001)."""

from __future__ import annotations

import pytest
from app.learning.models import Rating
from app.tutor.judge_schemas import (
    JUDGE_PROMPT_VERSION,
    JUDGE_SCHEMA_VERSION,
    JudgeGrade,
    JudgeMeta,
    JudgeVerdict,
    grade_to_rating,
    ungraded_meta,
)
from app.tutor.schemas import PROMPT_VERSION as TUTOR_PROMPT_VERSION
from app.tutor.schemas import SCHEMA_VERSION as TUTOR_SCHEMA_VERSION
from pydantic import ValidationError


def _meta() -> JudgeMeta:
    return ungraded_meta(model="fake", model_revision="rev-1", quantization="q4")


def test_grade_enum_is_exactly_the_four_fsrs_grades() -> None:
    assert {g.value for g in JudgeGrade} == {"again", "hard", "good", "easy"}


def test_grade_maps_one_to_one_onto_rating() -> None:
    # Every grade maps to a distinct Rating, and every Rating is covered.
    ratings = {grade_to_rating(g) for g in JudgeGrade}
    assert ratings == set(Rating)
    assert grade_to_rating(JudgeGrade.again) is Rating.again
    assert grade_to_rating(JudgeGrade.hard) is Rating.hard
    assert grade_to_rating(JudgeGrade.good) is Rating.good
    assert grade_to_rating(JudgeGrade.easy) is Rating.easy


def test_valid_verdict_round_trips() -> None:
    v = JudgeVerdict(
        grade=JudgeGrade.good,
        correction="",
        matched_points=["to lessen"],
        missed_points=[],
        confidence=0.9,
        meta=_meta(),
    )
    assert v.content_type == "generated"
    assert grade_to_rating(v.grade) is Rating.good
    # confidence is advisory; it is carried but is not a Rating.
    assert 0.0 <= v.confidence <= 1.0


def test_content_type_is_fixed_generated() -> None:
    # A model cannot claim a verdict is curated: the literal rejects anything else.
    with pytest.raises(ValidationError):
        JudgeVerdict.model_validate(
            {
                "content_type": "curated",
                "grade": "good",
                "confidence": 0.5,
                "meta": _meta().model_dump(),
            }
        )


def test_confidence_out_of_range_is_rejected() -> None:
    for bad in (-0.1, 1.1):
        with pytest.raises(ValidationError):
            JudgeVerdict(grade=JudgeGrade.good, confidence=bad, meta=_meta())


def test_invalid_grade_is_rejected() -> None:
    with pytest.raises(ValidationError):
        JudgeVerdict.model_validate(
            {"grade": "brilliant", "confidence": 0.5, "meta": _meta().model_dump()}
        )


def test_extra_fields_forbidden() -> None:
    with pytest.raises(ValidationError):
        JudgeVerdict.model_validate(
            {
                "grade": "good",
                "confidence": 0.5,
                "meta": _meta().model_dump(),
                "smuggled": "x",
            }
        )


def test_judge_versions_are_distinct_from_tutor_versions() -> None:
    # The judge is a separate contract; its versions must not collide with the
    # generation-tutor versions so grades and generations stay independently
    # attributable.
    assert JUDGE_PROMPT_VERSION != TUTOR_PROMPT_VERSION
    assert JUDGE_SCHEMA_VERSION != TUTOR_SCHEMA_VERSION


def test_meta_carries_rubric_version() -> None:
    meta = _meta()
    assert meta.rubric_version
    assert meta.prompt_version == JUDGE_PROMPT_VERSION
    assert meta.schema_version == JUDGE_SCHEMA_VERSION
