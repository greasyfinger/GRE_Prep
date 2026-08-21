"""Deterministic keyword-matching judge for E2E/browser tests only.

Gated behind ``GRE_ENABLE_TEST_JUDGE`` (never production). Lets Playwright
exercise the full judge-driven flow without a running MLX server, by grading the
learner's typed understanding against the curated definition with simple token
overlap — deterministic and offline.
"""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.tutor.context import build_tutor_context
from app.tutor.judge_schemas import (
    JudgeGrade,
    JudgeVerdict,
    ungraded_meta,
)
from app.tutor.judge_service import JudgeResult

_STOPWORDS = {
    "a",
    "an",
    "the",
    "to",
    "of",
    "or",
    "and",
    "is",
    "be",
    "in",
    "on",
    "it",
    "that",
    "this",
    "with",
    "for",
    "as",
    "by",
    "something",
    "someone",
}


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in _STOPWORDS and len(w) > 2}


class TestJudge:
    """Grades by token overlap between understanding and curated definition.

    Deterministic mapping (no model): high overlap -> easy/good, some -> hard,
    none -> again. Read-only, no tools — same contract as the real JudgeService.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def grade(self, *, word_id: int, understanding: str) -> JudgeResult:
        try:
            context = build_tutor_context(self._session, word_id)
        except LookupError:
            return JudgeResult(graded=False, verdict=None, error="Word not found.")

        definition_text = " ".join(d.definition for d in context.definitions)
        def_tokens = _tokens(definition_text)
        said = _tokens(understanding)
        overlap = def_tokens & said
        ratio = (len(overlap) / len(def_tokens)) if def_tokens else 0.0

        if ratio >= 0.6:
            grade = JudgeGrade.easy
        elif ratio >= 0.3:
            grade = JudgeGrade.good
        elif ratio > 0.0:
            grade = JudgeGrade.hard
        else:
            grade = JudgeGrade.again

        matched = sorted(overlap)
        missed = sorted(def_tokens - said)[:5]
        correction = (
            ""
            if grade in (JudgeGrade.good, JudgeGrade.easy)
            else f"Closer: {context.word} means {definition_text}."
        )
        verdict = JudgeVerdict(
            grade=grade,
            correction=correction,
            matched_points=matched,
            missed_points=missed,
            confidence=round(min(1.0, 0.5 + ratio / 2), 2),
            meta=ungraded_meta(model="test-judge", model_revision="e2e", quantization="none"),
        )
        return JudgeResult(graded=True, verdict=verdict)
