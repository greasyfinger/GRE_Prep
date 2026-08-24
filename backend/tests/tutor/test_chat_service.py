"""TutorService.chat: unit tests for the multi-turn grounded chat method."""

from __future__ import annotations

from app.tutor.llm import ToolTurn
from app.tutor.service import TutorService
from sqlalchemy.orm import Session

from tests.tutor.conftest import FakeLlm, final


def _service(session: Session, model: object, **kw: object) -> TutorService:
    return TutorService(
        session,
        client=model,  # type: ignore[arg-type]
        model_name="fake",
        model_revision="rev-1",
        quantization="q4",
        cache={},
        **kw,  # type: ignore[arg-type]
    )


_MSG = [{"role": "user", "content": "What does abate mean?"}]


def test_chat_returns_reply_on_success(seeded: Session, word_id: int) -> None:
    model = FakeLlm([final("Abate means to lessen in intensity.")])
    result = _service(seeded, model).chat(word_id=word_id, messages=_MSG)
    assert result.available is True
    assert "lessen" in result.reply.lower()


def test_chat_available_false_when_client_is_none(seeded: Session, word_id: int) -> None:
    result = TutorService(seeded, client=None).chat(word_id=word_id, messages=_MSG)
    assert result.available is False
    assert result.reply == ""


def test_chat_available_false_when_client_raises(seeded: Session, word_id: int) -> None:
    class BoomModel:
        def generate_with_tools(
            self, messages: list[object], tool_schemas: list[object]
        ) -> ToolTurn:
            raise RuntimeError("model crashed")

    result = _service(seeded, BoomModel()).chat(word_id=word_id, messages=_MSG)
    assert result.available is False
    assert result.reply == ""


def test_chat_history_is_capped(seeded: Session, word_id: int) -> None:
    """Even if the caller sends many messages, only the last 12 reach the model."""
    model = FakeLlm([final("ok")])
    # 20 messages -> after cap + system message, model receives 13 (system + 12 history).
    many = [{"role": "user", "content": f"msg {i}"} for i in range(20)]
    result = _service(seeded, model).chat(word_id=word_id, messages=many)
    assert result.available is True
    # The first call's messages: system + up to 12 history turns.
    assert len(model.calls[0]) == 13  # 1 system + 12 history


def test_chat_passes_assistant_turns_as_ai_messages(seeded: Session, word_id: int) -> None:
    from langchain_core.messages import AIMessage

    model = FakeLlm([final("sure")])
    conv = [
        {"role": "user", "content": "Explain abate."},
        {"role": "assistant", "content": "Abate means to lessen."},
        {"role": "user", "content": "Give an example."},
    ]
    _service(seeded, model).chat(word_id=word_id, messages=conv)
    call_msgs = model.calls[0]
    # Second message (index 1) is the first user turn; third (index 2) is the
    # assistant reply and should be an AIMessage.
    assert isinstance(call_msgs[2], AIMessage)


def test_chat_returns_empty_reply_on_empty_model_text(seeded: Session, word_id: int) -> None:
    model = FakeLlm([ToolTurn(text="")])
    result = _service(seeded, model).chat(word_id=word_id, messages=_MSG)
    assert result.available is True
    assert result.reply == ""
