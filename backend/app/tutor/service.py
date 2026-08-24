"""Tutor service: validation/repair, timeout, cache, and graceful fallback.

Wraps the bounded graph (P4-005) with production concerns, now on the shared
LangChain seam (M4-007):

- **LangChain-owned parsing**: the model's final text is parsed with LangChain's
  ``PydanticOutputParser`` into the requested action's schema. On failure, one
  repair turn is attempted with the parser's format instructions; a second
  failure yields a safe ``unavailable`` result rather than leaking malformed
  content. (Small local MLX models are unreliable at native structured output
  while also tool-calling, so the tutor parses the graph's final text; the judge
  and reactive tutor, which are single-shot and tool-free, use
  ``LlmClient.structured`` directly.)
- **Timeout**: the whole run is bounded by a wall-clock timeout. A timeout yields
  ``unavailable`` (the core study flow is never blocked).
- **Cache**: identical (word, action, instruction, prompt/schema version,
  context hash) requests return the cached artifact, marked cached.
- **Graceful fallback**: any model/tool/timeout failure returns a structured
  "unavailable" result; the caller keeps working. No exception escapes.
"""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.output_parsers import JsonOutputParser, PydanticOutputParser
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.tutor.context import build_tutor_context
from app.tutor.graph import run_tutor_graph
from app.tutor.llm import LlmClient
from app.tutor.schemas import (
    PROMPT_VERSION as _PROMPT_VERSION,
)
from app.tutor.schemas import (
    SCHEMA_VERSION as _SCHEMA_VERSION,
)
from app.tutor.schemas import (
    GenerationMeta,
    TutorAction,
    tutor_response_model,
)


@dataclass
class TutorResult:
    """A tutor response envelope handed to the API.

    Exactly one of ``response`` (a validated generated artifact) or ``error`` is
    meaningful. ``available`` is False for any fallback (model down, timeout,
    unrepairable output); the caller renders a fallback UI and keeps studying.
    """

    action: TutorAction
    available: bool
    cached: bool = False
    response: dict[str, Any] | None = None  # validated model_dump of the schema
    error: str | None = None
    tool_calls_made: int = 0  # how many allowlisted tool calls the graph ran


@dataclass
class ChatResult:
    """Result of a single multi-turn chat turn.

    ``available`` is False for any graceful fallback (model down, timeout,
    any exception).  ``reply`` is the assistant's plain-text response; empty
    string when ``available`` is False.
    """

    available: bool
    reply: str = ""


@dataclass
class _CacheEntry:
    result: dict[str, Any]


class TutorService:
    """Orchestrates one tutor request end to end, safely."""

    def __init__(
        self,
        session: Session,
        *,
        client: LlmClient | None,
        model_name: str = "unknown",
        model_revision: str = "unknown",
        quantization: str = "unknown",
        timeout_seconds: float = 30.0,
        cache: dict[str, _CacheEntry] | None = None,
    ) -> None:
        self._session = session
        self._client = client
        self._model_name = model_name
        self._model_revision = model_revision
        self._quantization = quantization
        self._timeout = timeout_seconds
        # Process-local cache; a persistent cache is a later concern.
        self._cache = cache if cache is not None else _GLOBAL_CACHE

    def generate(self, *, word_id: int, action: TutorAction, instruction: str = "") -> TutorResult:
        """Produce a validated generated artifact, or a safe fallback."""
        if self._client is None:
            return TutorResult(action=action, available=False, error="Tutor model not configured.")

        try:
            context = build_tutor_context(self._session, word_id)
        except LookupError:
            return TutorResult(action=action, available=False, error="Word not found.")

        cache_key = self._cache_key(context.word_id, context.source_hashes, action, instruction)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return TutorResult(
                action=action, available=True, cached=True, response=dict(cached.result)
            )

        meta = GenerationMeta(
            model=self._model_name,
            model_revision=self._model_revision,
            quantization=self._quantization,
            prompt_version=context.prompt_version,
            schema_version=_SCHEMA_VERSION,
            source_hashes=list(context.source_hashes),
        )

        try:
            validated, tool_calls = self._run_with_timeout(context, action, instruction, meta)
        except FuturesTimeout:
            return TutorResult(
                action=action, available=False, error="Tutor timed out; try again later."
            )
        except Exception as exc:  # any model/graph failure -> safe fallback
            return TutorResult(action=action, available=False, error=f"Tutor unavailable: {exc}")

        if validated is None:
            return TutorResult(
                action=action,
                available=False,
                error="Tutor could not produce a valid response.",
                tool_calls_made=tool_calls,
            )

        self._cache[cache_key] = _CacheEntry(result=validated)
        return TutorResult(
            action=action, available=True, response=validated, tool_calls_made=tool_calls
        )

    def chat(
        self,
        *,
        word_id: int,
        messages: list[dict[str, str]],
    ) -> ChatResult:
        """Produce a single grounded free-text reply for a multi-turn chat.

        ``messages`` is the running conversation as a list of
        ``{"role": "user"|"assistant", "content": str}`` dicts, newest last.
        History is capped to the last :data:`_CHAT_HISTORY_LIMIT` messages before
        the model call.  Any failure returns ``ChatResult(available=False)`` —
        the caller always gets HTTP 200.
        """
        if self._client is None:
            return ChatResult(available=False)

        try:
            context = build_tutor_context(self._session, word_id)
        except LookupError:
            return ChatResult(available=False)

        system_prompt = (
            "You are a concise GRE vocabulary tutor. "
            "Answer ONLY using the verified facts provided below — "
            "do NOT invent etymology, example sentences, dates, or quotations "
            "that are not in the context. "
            "Be conversational and brief.\n\n"
            "--- WORD CONTEXT ---\n"
            f"{context.render_prompt_context()}\n"
            "--- END CONTEXT ---"
        )

        # Cap history and convert to LangChain messages.
        capped = messages[-_CHAT_HISTORY_LIMIT:]
        lc_messages: list[BaseMessage] = [SystemMessage(content=system_prompt)]
        for msg in capped:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "assistant":
                lc_messages.append(AIMessage(content=content))
            else:
                lc_messages.append(HumanMessage(content=content))

        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(self._client.generate_with_tools, lc_messages, [])
        try:
            turn = future.result(timeout=self._timeout)
        except FuturesTimeout:
            pool.shutdown(wait=False)
            return ChatResult(available=False)
        except Exception:
            pool.shutdown(wait=False)
            return ChatResult(available=False)
        pool.shutdown(wait=True)

        reply = turn.text.strip() if turn.text else ""
        return ChatResult(available=True, reply=reply)

    def _run_with_timeout(
        self, context: Any, action: TutorAction, instruction: str, meta: GenerationMeta
    ) -> tuple[dict[str, Any] | None, int]:
        # NOTE: do not use ``with ThreadPoolExecutor(...)`` here. The context
        # manager's __exit__ calls shutdown(wait=True), which blocks until the
        # worker finishes even after ``future.result`` raised TimeoutError — so
        # a hung model would still block ``generate`` for the model's full
        # duration, defeating the wall-clock bound. Instead we shut the pool
        # down with wait=False on timeout so the call returns promptly and the
        # orphaned worker is abandoned (the daemon thread dies with the process).
        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(self._run_and_validate, context, action, instruction, meta)
        try:
            result = future.result(timeout=self._timeout)
        except FuturesTimeout:
            pool.shutdown(wait=False)
            raise
        pool.shutdown(wait=True)
        return result

    def _run_and_validate(
        self, context: Any, action: TutorAction, instruction: str, meta: GenerationMeta
    ) -> tuple[dict[str, Any] | None, int]:
        assert self._client is not None
        model_cls = tutor_response_model(action)
        parser: PydanticOutputParser[BaseModel] = PydanticOutputParser(pydantic_object=model_cls)
        result = run_tutor_graph(
            session=self._session,
            client=self._client,
            context=context,
            action=action.value,
            instruction=instruction or _default_instruction(action),
            answer_hint=_answer_hint(model_cls),
        )

        validated = _try_validate(result.final_text, parser, meta)
        if validated is not None:
            return validated, result.tool_calls_made

        # One repair attempt: re-run with an explicit validation complaint plus
        # the concrete required-field hint.
        repair_messages = [
            *result.messages,
            HumanMessage(
                content=(
                    "Your previous output was not valid JSON for the required "
                    "schema. Reply with ONLY a JSON object and no prose. "
                    f"{_answer_hint(model_cls)}"
                )
            ),
        ]
        repair_turn = self._client.generate_with_tools(repair_messages, [])
        return _try_validate(repair_turn.text, parser, meta), result.tool_calls_made

    def _cache_key(
        self, word_id: int, source_hashes: list[str], action: TutorAction, instruction: str
    ) -> str:
        payload = {
            "word_id": word_id,
            "action": action.value,
            "instruction": instruction,
            "sources": sorted(source_hashes),
            "prompt": _PROMPT_VERSION,
            "schema": _SCHEMA_VERSION,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _try_validate(
    text: str, parser: PydanticOutputParser[BaseModel], meta: GenerationMeta
) -> dict[str, Any] | None:
    """Parse ``text`` into the schema with LangChain's parser + stamp meta.

    The server always stamps authoritative ``meta`` (model/prompt/schema versions
    + source hashes) and forces ``content_type``, so a model that omits or fudges
    them cannot corrupt provenance. LangChain's ``JsonOutputParser`` owns the JSON
    extraction (fences/prose handling); we then inject the server-owned fields and
    let the Pydantic model own final schema validation.
    """
    try:
        data = JsonOutputParser().parse(text)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    data["meta"] = meta.model_dump()
    data.pop("content_type", None)  # fixed by the schema; never trust the model
    try:
        obj = parser.pydantic_object.model_validate(data)
    except Exception:
        return None
    dumped: dict[str, Any] = obj.model_dump()
    return dumped


def _answer_hint(model_cls: type[BaseModel]) -> str:
    """A concrete hint describing the required JSON fields for a response model.

    Small models emit schema-shaped output far more reliably when shown the exact
    field names. ``meta``/``content_type`` are stamped by the server, so they are
    excluded from the hint.
    """
    schema = model_cls.model_json_schema()
    props = schema.get("properties", {})
    fields = [name for name in props if name not in ("meta", "content_type", "citations")]
    example = ", ".join(f'"{f}": ...' for f in fields)
    return f"The JSON must have exactly these fields: {{{example}}}."


def _default_instruction(action: TutorAction) -> str:
    return {
        TutorAction.explain: "Explain the word simply.",
        TutorAction.etymology: "Explain the sourced etymology in plain language.",
        TutorAction.examples: "Give short original example sentences.",
        TutorAction.compare: "Contrast the word with a confusable word.",
        TutorAction.mnemonic: "Create a memorable mnemonic.",
        TutorAction.quiz: "Write a multiple-choice question for the word.",
    }[action]


_GLOBAL_CACHE: dict[str, _CacheEntry] = {}

# Maximum number of conversation turns forwarded to the model for chat.
# Keeps prompts bounded; the caller may send a longer history.
_CHAT_HISTORY_LIMIT: int = 12
