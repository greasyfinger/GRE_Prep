"""Tutor service: validation/repair, timeout, cache, fallback (P4-005)."""

from __future__ import annotations

import time

from app.tutor.model import ModelMessage, ModelTurn
from app.tutor.schemas import TutorAction
from app.tutor.service import TutorService
from sqlalchemy.orm import Session

from tests.tutor.conftest import FakeModel, final


def _service(session: Session, model: object, **kw: object) -> TutorService:
    return TutorService(
        session,
        model=model,  # type: ignore[arg-type]
        model_name="fake",
        model_revision="rev-1",
        quantization="q4",
        cache={},  # isolated per test
        **kw,  # type: ignore[arg-type]
    )


def test_valid_response_is_validated_and_labeled(seeded: Session, word_id: int) -> None:
    model = FakeModel([final('{"explanation": "to become less intense"}')])
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is True
    assert result.response is not None
    assert result.response["content_type"] == "generated"
    # Server stamps authoritative meta with explicit versions + source hashes.
    assert result.response["meta"]["model"] == "fake"
    assert result.response["meta"]["prompt_version"]
    assert result.response["meta"]["source_hashes"]


def test_model_cannot_forge_content_type(seeded: Session, word_id: int) -> None:
    # Even if the model claims content_type "curated", the schema forces
    # "generated".
    model = FakeModel([final('{"explanation": "x", "content_type": "curated"}')])
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is True
    assert result.response is not None
    assert result.response["content_type"] == "generated"


def test_malformed_output_is_repaired(seeded: Session, word_id: int) -> None:
    # First output is prose (not JSON); the repair turn returns valid JSON.
    model = FakeModel(
        [
            final("Sure! Here's an explanation: abate means to lessen."),
            final('{"explanation": "abate means to lessen"}'),
        ]
    )
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is True
    assert result.response is not None
    assert "lessen" in result.response["explanation"]


def test_unrepairable_output_falls_back(seeded: Session, word_id: int) -> None:
    # Both the answer and the repair are non-JSON prose -> safe fallback.
    model = FakeModel([final("not json"), final("still not json")])
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is False
    assert result.response is None
    assert result.error


def test_no_model_configured_is_graceful(seeded: Session, word_id: int) -> None:
    # Tutor down/not configured: never raises; returns an unavailable result so
    # the core study flow keeps working.
    result = TutorService(seeded, model=None).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is False
    assert result.error


def test_model_exception_is_caught(seeded: Session, word_id: int) -> None:
    class BoomModel:
        def generate(self, messages: list[ModelMessage]) -> ModelTurn:
            raise RuntimeError("model crashed")

    result = _service(seeded, BoomModel()).generate(word_id=word_id, action=TutorAction.explain)
    assert result.available is False
    assert "unavailable" in (result.error or "").lower()


def test_timeout_is_enforced(seeded: Session, word_id: int) -> None:
    class SlowModel:
        def generate(self, messages: list[ModelMessage]) -> ModelTurn:
            time.sleep(2.0)
            return final('{"explanation": "too late"}')

    result = _service(seeded, SlowModel(), timeout_seconds=0.2).generate(
        word_id=word_id, action=TutorAction.explain
    )
    assert result.available is False
    assert "timed out" in (result.error or "").lower()


def test_identical_request_is_cached(seeded: Session, word_id: int) -> None:
    model = FakeModel(
        [
            final('{"explanation": "first"}'),
            final('{"explanation": "second"}'),
        ]
    )
    svc = _service(seeded, model)
    first = svc.generate(word_id=word_id, action=TutorAction.explain)
    second = svc.generate(word_id=word_id, action=TutorAction.explain)
    assert first.cached is False
    assert second.cached is True
    # The cached hit returns the first artifact and did not consult the model
    # again (only one generate call happened).
    assert second.response == first.response
    assert len(model.calls) == 1


def test_quiz_action_produces_valid_quiz(seeded: Session, word_id: int) -> None:
    model = FakeModel(
        [final('{"question": "abate means?", "options": ["lessen", "grow"], "answer_index": 0}')]
    )
    result = _service(seeded, model).generate(word_id=word_id, action=TutorAction.quiz)
    assert result.available is True
    assert result.response is not None
    assert result.response["options"][result.response["answer_index"]] == "lessen"
