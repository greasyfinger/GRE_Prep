"""Shared LangChain seam over the local MLX model (M4-007).

This is the ONE place the app talks to the LLM. Both the generation tutor and
the judge/reactive tutor go through this seam, so there is a single idiomatic
LangChain integration instead of a hand-rolled shim.

Design:

- **LangChain owns the interaction.** We use real LangChain message types
  (``SystemMessage``/``HumanMessage``/``AIMessage``/``ToolMessage``),
  ``with_structured_output`` for parsing into a validated Pydantic object, and
  ``bind_tools`` for the allowlisted tools. There is no bespoke JSON scraping.
- **Lazy + injectable.** The concrete client wraps ``langchain_openai.ChatOpenAI``
  but is only constructed on first use, so importing this module never needs a
  running model. Tests inject a :class:`FakeLlm` implementing the same protocol
  with no network.
- **Small local models are unreliable at native structured output**, so the
  structured helper leans on LangChain's own parser (``with_structured_output``)
  and surfaces a parse failure as ``None`` for the caller to handle (repair or
  graceful fallback) — the resilience is LangChain's, not ours.

The seam deliberately exposes only two capabilities, because that is all the
tutor and judge need:

1. :meth:`LlmClient.structured` — one-shot: messages + schema -> parsed object
   (used by the judge and reactive tutor, which are single-shot).
2. :meth:`LlmClient.generate_with_tools` — one turn that may request an
   allowlisted tool (used by the bounded LangGraph loop).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, TypeVar

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
)
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ToolRequest:
    """A model's request to call one allowlisted tool."""

    name: str
    arguments: dict[str, object]


@dataclass(frozen=True)
class ToolTurn:
    """One model turn from :meth:`LlmClient.generate_with_tools`.

    ``text`` is the assistant content. ``tool_request`` is set when the model
    asked to call a tool. The bounded graph decides what to do next.
    """

    text: str = ""
    tool_request: ToolRequest | None = None


class LlmClient(Protocol):
    """The minimal LLM interface the tutor and judge depend on.

    Implemented by :class:`ChatModelClient` (real, over LangChain) and by fakes
    in tests. Keeping this a Protocol is the OO seam that lets the rest of the
    code depend on an interface, never on ``langchain_openai`` internals.
    """

    def structured(self, messages: list[BaseMessage], schema: type[T]) -> T | None:
        """Return a validated ``schema`` instance parsed from the model, or None.

        ``None`` means the model could not produce output matching ``schema``
        (the caller repairs or falls back gracefully). Implementations must not
        raise for ordinary parse failures.
        """
        ...

    def generate_with_tools(
        self, messages: list[BaseMessage], tool_schemas: list[dict[str, object]]
    ) -> ToolTurn:
        """Produce one turn, optionally requesting an allowlisted tool."""
        ...


@dataclass
class ChatModelClient:
    """Real :class:`LlmClient` over a local OpenAI-compatible MLX server.

    Wraps ``langchain_openai.ChatOpenAI``. Constructed lazily so importing this
    module never requires a running model; the wall-clock timeout is enforced by
    the service layer that calls into this seam.
    """

    base_url: str
    model_name: str
    api_key: str = "not-needed-for-local"
    temperature: float = 0.2
    max_tokens: int = 512
    _model: object = field(default=None, repr=False)

    def _chat(self) -> object:
        if self._model is None:
            from langchain_openai import ChatOpenAI

            self._model = ChatOpenAI(
                base_url=self.base_url,
                api_key=self.api_key,
                model=self.model_name,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                timeout=None,  # service layer enforces the wall-clock bound
            )
        return self._model

    def structured(self, messages: list[BaseMessage], schema: type[T]) -> T | None:
        chat = self._chat()
        # LangChain owns the parsing: with_structured_output binds the schema and
        # returns a validated Pydantic instance (or raises, which we treat as a
        # parse miss so the caller can repair/fall back). We pin
        # method="function_calling" because local OpenAI-compatible MLX servers
        # (mlx_lm) support tool/function-calling reliably but not json_mode /
        # json_schema structured-output modes.
        structured = chat.with_structured_output(schema, method="function_calling")  # type: ignore[attr-defined]
        try:
            result = structured.invoke(messages)
        except Exception:
            return None
        return result if isinstance(result, schema) else None

    def generate_with_tools(
        self, messages: list[BaseMessage], tool_schemas: list[dict[str, object]]
    ) -> ToolTurn:
        chat = self._chat()
        bound = chat.bind_tools(tool_schemas) if tool_schemas else chat  # type: ignore[attr-defined]
        response = bound.invoke(messages)  # type: ignore[union-attr]
        return _turn_from_ai_message(response)


def _turn_from_ai_message(response: object) -> ToolTurn:
    """Translate a LangChain AIMessage into our small ToolTurn."""
    text = ""
    if isinstance(response, AIMessage):
        text = response.content if isinstance(response.content, str) else ""
    calls = getattr(response, "tool_calls", None) or []
    if calls:
        first = calls[0]
        return ToolTurn(
            text=text,
            tool_request=ToolRequest(
                name=str(first.get("name", "")),
                arguments=dict(first.get("args", {}) or {}),
            ),
        )
    return ToolTurn(text=text)


def build_chat_client(*, base_url: str, model_name: str) -> ChatModelClient | None:
    """Construct the real client, or ``None`` when no server URL is configured.

    ``None`` is the graceful-degradation signal: the caller renders an
    "unavailable" result and the core study flow keeps working.
    """
    if not base_url.strip():
        return None
    return ChatModelClient(base_url=base_url, model_name=model_name)
