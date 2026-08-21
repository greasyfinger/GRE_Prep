"""Judge service tests (M4-002): grading, safety, and graceful fallback.

All tests drive a deterministic FakeJudge implementing the shared LlmClient
seam — no network, no real model. The real MLX path is exercised only by the
opt-in judge smoke script.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from app.learning.models import Rating
from app.tutor.judge_schemas import (
    JUDGE_PROMPT_VERSION,
    JudgeGrade,
    JudgeVerdictDraft,
    grade_to_rating,
)
from app.tutor.judge_service import JudgeService
from app.tutor.llm import ToolTurn
from langchain_core.messages import BaseMessage
from pydantic import BaseModel
from sqlalchemy.orm import Session


def _draft(
    grade: JudgeGrade,
    *,
    confidence: float = 0.9,
    correction: str = "",
    matched_points: list[str] | None = None,
    missed_points: list[str] | None = None,
) -> JudgeVerdictDraft:
    return JudgeVerdictDraft(
        grade=grade,
        confidence=confidence,
        correction=correction,
        matched_points=matched_points or [],
        missed_points=missed_points or [],
    )


class FakeJudge:
    """A scripted LlmClient whose ``structured`` returns a canned verdict.

    ``responder`` receives the message list so a test can react to the prompt
    (e.g. return None to simulate unparseable output, or sleep to force a
    timeout). ``captured`` records the messages the judge was given, so a test
    can assert what the judge was (and was not) shown.
    """

    def __init__(self, responder: Callable[[list[BaseMessage]], object]) -> None:
        self._responder = responder
        self.captured: list[list[BaseMessage]] = []

    def structured(self, messages: list[BaseMessage], schema: type[BaseModel]) -> object:
        self.captured.append(list(messages))
        return self._responder(messages)

    def generate_with_tools(
        self, messages: list[BaseMessage], tool_schemas: list[dict[str, object]]
    ) -> ToolTurn:  # pragma: no cover - the judge never calls tools
        raise AssertionError("the judge must never call tools")


def _service(session: Session, client: object, **kw: object) -> JudgeService:
    return JudgeService(
        session,
        client=client,  # type: ignore[arg-type]
        model_name="fake",
        model_revision="rev-1",
        quantization="q4",
        **kw,  # type: ignore[arg-type]
    )


def test_correct_understanding_is_graded_good(seeded: Session, word_id: int) -> None:
    judge = FakeJudge(lambda _m: _draft(JudgeGrade.good, matched_points=["to lessen"]))
    result = _service(seeded, judge).grade(word_id=word_id, understanding="to lessen or die down")
    assert result.graded is True
    assert result.verdict is not None
    assert result.verdict.grade is JudgeGrade.good
    assert grade_to_rating(result.verdict.grade) is Rating.good


def test_wrong_understanding_grades_again_with_correction(seeded: Session, word_id: int) -> None:
    judge = FakeJudge(
        lambda _m: _draft(
            JudgeGrade.again,
            correction="Abate means to lessen, not increase.",
            missed_points=["means to lessen"],
        )
    )
    result = _service(seeded, judge).grade(word_id=word_id, understanding="to grow bigger")
    assert result.graded is True
    assert result.verdict is not None
    assert grade_to_rating(result.verdict.grade) is Rating.again
    assert "lessen" in result.verdict.correction


def test_server_stamps_authoritative_meta(seeded: Session, word_id: int) -> None:
    # Even if the model returns a bogus meta, the server overwrites it.
    judge = FakeJudge(lambda _m: _draft(JudgeGrade.good))
    result = _service(seeded, judge).grade(word_id=word_id, understanding="to lessen")
    assert result.verdict is not None
    assert result.verdict.meta.prompt_version == JUDGE_PROMPT_VERSION
    assert result.verdict.meta.model == "fake"
    assert result.verdict.content_type == "generated"


def test_judge_is_shown_only_curated_definition_not_sourced_facts(
    seeded: Session, word_id: int
) -> None:
    # The judge must grade against the curated definition ONLY. Prove the prompt
    # contains the curated definition marker but no sourced ETYMOLOGY/relations
    # blocks (which would let it grade on facts outside the definition).
    judge = FakeJudge(lambda _m: _draft(JudgeGrade.good))
    _service(seeded, judge).grade(word_id=word_id, understanding="to lessen")
    prompt = "\n".join(
        m.content for m in judge.captured[0] if isinstance(m.content, str)
    )
    assert "(curated)" in prompt
    assert "LEARNER UNDERSTANDING" in prompt
    assert "ETYMOLOGY" not in prompt  # sourced facts are not the yardstick
    assert "SYNONYM" not in prompt.upper().replace("LEARNER", "")


def test_unparseable_output_is_ungraded(seeded: Session, word_id: int) -> None:
    # structured() returns None (model could not match the schema) -> ungraded.
    judge = FakeJudge(lambda _m: None)
    result = _service(seeded, judge).grade(word_id=word_id, understanding="x")
    assert result.graded is False
    assert result.verdict is None
    assert result.error


def test_no_client_is_ungraded(seeded: Session, word_id: int) -> None:
    result = JudgeService(seeded, client=None).grade(word_id=word_id, understanding="x")
    assert result.graded is False
    assert result.error


def test_model_exception_is_ungraded(seeded: Session, word_id: int) -> None:
    def _boom(_m: list[BaseMessage]) -> object:
        raise RuntimeError("model crashed")

    result = _service(seeded, FakeJudge(_boom)).grade(word_id=word_id, understanding="x")
    assert result.graded is False
    assert "unavailable" in (result.error or "").lower()


def test_timeout_is_ungraded(seeded: Session, word_id: int) -> None:
    def _slow(_m: list[BaseMessage]) -> object:
        time.sleep(2.0)
        return _draft(JudgeGrade.good)

    started = time.perf_counter()
    result = _service(seeded, FakeJudge(_slow), timeout_seconds=0.2).grade(
        word_id=word_id, understanding="x"
    )
    elapsed = time.perf_counter() - started
    assert result.graded is False
    assert "timed out" in (result.error or "").lower()
    assert elapsed < 1.5, f"grade() blocked for {elapsed:.2f}s past the 0.2s timeout"


def test_unknown_word_is_ungraded(seeded: Session) -> None:
    judge = FakeJudge(lambda _m: _draft(JudgeGrade.good))
    result = _service(seeded, judge).grade(word_id=999999, understanding="x")
    assert result.graded is False
    assert result.error


def test_judge_never_calls_tools(seeded: Session, word_id: int) -> None:
    # FakeJudge.generate_with_tools raises; a successful grade proves the judge
    # path never routes through tools.
    judge = FakeJudge(lambda _m: _draft(JudgeGrade.good))
    result = _service(seeded, judge).grade(word_id=word_id, understanding="to lessen")
    assert result.graded is True
