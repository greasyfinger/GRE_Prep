"""Reactive tutor (remediation) service tests (M4-002b).

Drives a deterministic FakeTutor implementing the shared LlmClient seam — no
network, no real model.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from app.tutor.judge_schemas import RemediationDraft
from app.tutor.llm import ToolTurn
from app.tutor.remediation_service import RemediationService
from langchain_core.messages import BaseMessage
from pydantic import BaseModel
from sqlalchemy.orm import Session


def _draft(**kw: str) -> RemediationDraft:
    return RemediationDraft(
        what_was_wrong=kw.get("what_was_wrong", "You had the direction reversed."),
        why=kw.get("why", "Abate means to lessen or reduce, per the definition."),
        example=kw.get("example", "The storm finally began to abate by evening."),
        memory_hook=kw.get("memory_hook", "a-BATE = a beating that dies down."),
    )


class FakeTutor:
    """A scripted LlmClient whose ``structured`` returns a canned remediation."""

    def __init__(self, responder: Callable[[list[BaseMessage]], object]) -> None:
        self._responder = responder
        self.captured: list[list[BaseMessage]] = []

    def structured(self, messages: list[BaseMessage], schema: type[BaseModel]) -> object:
        self.captured.append(list(messages))
        return self._responder(messages)

    def generate_with_tools(
        self, messages: list[BaseMessage], tool_schemas: list[dict[str, object]]
    ) -> ToolTurn:  # pragma: no cover - reactive tutor is single-shot, no tools
        raise AssertionError("the reactive tutor must not call tools")


def _service(session: Session, client: object, **kw: object) -> RemediationService:
    return RemediationService(
        session,
        client=client,  # type: ignore[arg-type]
        model_name="fake",
        model_revision="rev-1",
        quantization="q4",
        **kw,  # type: ignore[arg-type]
    )


def test_remediation_happy_path(seeded: Session, word_id: int) -> None:
    tutor = FakeTutor(lambda _m: _draft())
    result = _service(seeded, tutor).remediate(
        word_id=word_id, correction="Abate means to lessen, not grow.", missed_points=["lessen"]
    )
    assert result.available is True
    assert result.response is not None
    assert result.response.content_type == "generated"
    assert result.response.memory_hook
    assert result.response.meta.model == "fake"


def test_remediation_is_grounded_in_the_correction(seeded: Session, word_id: int) -> None:
    tutor = FakeTutor(lambda _m: _draft())
    _service(seeded, tutor).remediate(
        word_id=word_id,
        correction="Abate means to lessen, not to grow.",
        missed_points=["direction: lessen not grow"],
    )
    prompt = "\n".join(m.content for m in tutor.captured[0] if isinstance(m.content, str))
    assert "EXAMINER CORRECTION" in prompt
    assert "to lessen, not to grow" in prompt
    assert "direction: lessen not grow" in prompt
    # curated definition is present; the tutor is told not to invent facts.
    assert "(curated)" in prompt


def test_no_client_is_unavailable(seeded: Session, word_id: int) -> None:
    result = RemediationService(seeded, client=None).remediate(
        word_id=word_id, correction="x", missed_points=[]
    )
    assert result.available is False
    assert result.error


def test_unparseable_output_is_unavailable(seeded: Session, word_id: int) -> None:
    tutor = FakeTutor(lambda _m: None)
    result = _service(seeded, tutor).remediate(word_id=word_id, correction="x", missed_points=[])
    assert result.available is False
    assert result.response is None


def test_model_exception_is_unavailable(seeded: Session, word_id: int) -> None:
    def _boom(_m: list[BaseMessage]) -> object:
        raise RuntimeError("crash")

    result = _service(seeded, FakeTutor(_boom)).remediate(
        word_id=word_id, correction="x", missed_points=[]
    )
    assert result.available is False
    assert "unavailable" in (result.error or "").lower()


def test_timeout_is_unavailable(seeded: Session, word_id: int) -> None:
    def _slow(_m: list[BaseMessage]) -> object:
        time.sleep(2.0)
        return _draft()

    started = time.perf_counter()
    result = _service(seeded, FakeTutor(_slow), timeout_seconds=0.2).remediate(
        word_id=word_id, correction="x", missed_points=[]
    )
    elapsed = time.perf_counter() - started
    assert result.available is False
    assert "timed out" in (result.error or "").lower()
    assert elapsed < 1.5


def test_unknown_word_is_unavailable(seeded: Session) -> None:
    tutor = FakeTutor(lambda _m: _draft())
    result = _service(seeded, tutor).remediate(word_id=999999, correction="x", missed_points=[])
    assert result.available is False


def test_reactive_tutor_never_calls_tools(seeded: Session, word_id: int) -> None:
    tutor = FakeTutor(lambda _m: _draft())
    result = _service(seeded, tutor).remediate(word_id=word_id, correction="c", missed_points=[])
    assert result.available is True  # FakeTutor.generate_with_tools would raise
