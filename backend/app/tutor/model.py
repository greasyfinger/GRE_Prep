"""Tutor model adapter (P4-005).

The tutor speaks to a *local* OpenAI-compatible MLX server, configured only by
URL (docs/ARCHITECTURE.md -> Local deployment). We keep a tiny model-facing
protocol so:

- the graph depends on an interface, not on ``langchain_openai`` internals; and
- tests inject a deterministic fake model with no network.

A model turn returns either a final text answer or a request to call one
allowlisted tool. The concrete adapter builds an OpenAI-compatible chat client
via LangChain and binds the allowlisted tool schemas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, object]


@dataclass(frozen=True)
class ModelTurn:
    """One model response: final text, and/or a tool call request.

    ``text`` is the assistant content. ``tool_call`` is set when the model
    wants to call a tool. Both may be present; the graph decides based on
    whether a tool call is pending.
    """

    text: str = ""
    tool_call: ToolCall | None = None


@dataclass
class ModelMessage:
    """A message in the running conversation handed back to the model."""

    role: str  # system | user | assistant | tool
    content: str
    name: str | None = None  # tool name for role=="tool"


class TutorModel(Protocol):
    """Minimal interface the graph needs from a chat model."""

    def generate(self, messages: list[ModelMessage]) -> ModelTurn:
        """Produce the next turn given the running conversation."""
        ...


@dataclass
class OpenAICompatibleModel:
    """Adapter over a local OpenAI-compatible MLX server via LangChain.

    Constructed lazily so importing this module never requires a running model.
    The client is only built on first ``generate`` call. Network/timeout
    handling lives in the service layer that wraps ``generate``.
    """

    base_url: str
    model_name: str
    api_key: str = "not-needed-for-local"
    temperature: float = 0.2
    max_tokens: int = 512
    _client: object = field(default=None, repr=False)

    def _ensure_client(self) -> object:
        if self._client is None:
            from langchain_openai import ChatOpenAI

            self._client = ChatOpenAI(
                base_url=self.base_url,
                api_key=self.api_key,
                model=self.model_name,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                timeout=None,  # service layer enforces the wall-clock timeout
            )
        return self._client

    def generate(self, messages: list[ModelMessage]) -> ModelTurn:
        from langchain_core.messages import (
            AIMessage,
            HumanMessage,
            SystemMessage,
        )

        from app.tutor.tools import TOOL_REGISTRY

        client = self._ensure_client()
        # Bind allowlisted tool schemas so the model can request only those.
        tools = [spec.json_schema() for spec in TOOL_REGISTRY.values()]
        bound = client.bind_tools(tools) if tools else client  # type: ignore[attr-defined]

        lc_messages: list[object] = []
        for m in messages:
            if m.role == "system":
                lc_messages.append(SystemMessage(content=m.content))
            elif m.role == "user":
                lc_messages.append(HumanMessage(content=m.content))
            elif m.role == "assistant":
                lc_messages.append(AIMessage(content=m.content))
            elif m.role == "tool":
                # Replay tool results as reference text rather than a structured
                # ToolMessage: our abstraction does not carry the assistant's
                # tool_calls, and OpenAI-compatible servers (e.g. mlx_lm) reject
                # a tool message without a matching assistant tool_call id. The
                # sanitize step has already marked this content as data-only.
                lc_messages.append(HumanMessage(content=m.content))

        response = bound.invoke(lc_messages)  # type: ignore[union-attr]
        tool_call: ToolCall | None = None
        calls = getattr(response, "tool_calls", None) or []
        if calls:
            first = calls[0]
            tool_call = ToolCall(
                name=str(first.get("name", "")),
                arguments=dict(first.get("args", {}) or {}),
            )
        text = response.content if isinstance(response.content, str) else ""
        return ModelTurn(text=text, tool_call=tool_call)
