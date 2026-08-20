"""Semantic, allowlisted tutor tools (P4-005).

Two invariants make these safe (docs/ARCHITECTURE.md -> Tutor graph, docs/AGENTS
-> Safety and scope):

- **Semantic, not I/O**: a tool takes a *word* (a short string) and returns
  already-sourced facts from the local database. There is no fetch-URL, shell,
  code-exec, filesystem, or progress-write tool, so those capabilities cannot
  exist for the model to invoke.
- **Implementation-controlled + allowlisted**: the model is only ever *told*
  about tools in :data:`TOOL_REGISTRY`. Execution is done here, by name, after
  validating arguments with Pydantic. A tool call naming anything not in the
  registry is refused before any code runs.

Tools never execute text found in source data; they only look words up.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Etymology, LexicalRelation, Word

# Max characters any tool may return, so a tool result cannot blow the context.
MAX_TOOL_RESULT_CHARS = 1500


class WordLookupArgs(BaseModel):
    """Arguments accepted by the semantic lookup tools: only a word string."""

    model_config = ConfigDict(extra="forbid")

    word: str = Field(min_length=1, max_length=100)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[Session, BaseModel], str]

    def json_schema(self) -> dict[str, object]:
        """OpenAI-style function schema advertised to the model."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.args_model.model_json_schema(),
        }


def _normalize(word: str) -> str:
    return word.strip().lower()


def _lookup_etymology(session: Session, args: BaseModel) -> str:
    assert isinstance(args, WordLookupArgs)
    word = session.scalars(
        select(Word).where(Word.normalized == _normalize(args.word)).where(Word.is_active.is_(True))
    ).first()
    if word is None:
        return json.dumps({"word": args.word, "etymologies": [], "note": "word not in catalog"})
    rows = session.scalars(select(Etymology).where(Etymology.word_id == word.id)).all()
    if not rows:
        return json.dumps(
            {"word": args.word, "etymologies": [], "note": "No verified etymology available."}
        )
    payload = {
        "word": word.word,
        "etymologies": [
            {"text": e.text, "source": e.source_name, "license": e.license} for e in rows
        ],
    }
    return json.dumps(payload)[:MAX_TOOL_RESULT_CHARS]


def _lookup_lexical_relations(session: Session, args: BaseModel) -> str:
    assert isinstance(args, WordLookupArgs)
    word = session.scalars(
        select(Word).where(Word.normalized == _normalize(args.word)).where(Word.is_active.is_(True))
    ).first()
    if word is None:
        return json.dumps({"word": args.word, "relations": [], "note": "word not in catalog"})
    rows = session.scalars(select(LexicalRelation).where(LexicalRelation.word_id == word.id)).all()
    grouped: dict[str, list[str]] = {}
    for r in rows:
        grouped.setdefault(r.kind, []).append(r.target_lemma)
    payload = {
        "word": word.word,
        "relations": {k: sorted(v) for k, v in sorted(grouped.items())},
        "source": rows[0].source_name if rows else None,
    }
    return json.dumps(payload)[:MAX_TOOL_RESULT_CHARS]


# The allowlist. The model may only ever be told these exist, and only these
# names are dispatchable. Anything else is refused (see graph.authorize_tool).
TOOL_REGISTRY: dict[str, ToolSpec] = {
    "lookup_etymology": ToolSpec(
        name="lookup_etymology",
        description=(
            "Look up the sourced etymology for a single English word from the "
            "local verified catalog. Returns nothing to invent from."
        ),
        args_model=WordLookupArgs,
        handler=_lookup_etymology,
    ),
    "lookup_lexical_relations": ToolSpec(
        name="lookup_lexical_relations",
        description=(
            "Look up sourced synonyms/antonyms/hypernyms/related terms for a "
            "single English word from the local verified catalog."
        ),
        args_model=WordLookupArgs,
        handler=_lookup_lexical_relations,
    ),
}

ALLOWLISTED_TOOL_NAMES = frozenset(TOOL_REGISTRY)


class ToolAuthorizationError(Exception):
    """Raised when a requested tool is not on the allowlist."""


class ToolArgumentError(Exception):
    """Raised when tool arguments fail validation."""


def authorize_tool(name: str) -> ToolSpec:
    """Return the spec for an allowlisted tool, or refuse.

    This is the single gate: a name outside the registry can never be executed,
    which is what makes arbitrary-URL / shell / code / mutation tools impossible
    even if the model (or injected source text) asks for them.
    """
    spec = TOOL_REGISTRY.get(name)
    if spec is None:
        raise ToolAuthorizationError(f"tool {name!r} is not allowlisted")
    return spec


def execute_tool(session: Session, name: str, raw_args: object) -> str:
    """Authorize, validate arguments, then execute an allowlisted tool.

    Malformed arguments raise :class:`ToolArgumentError` (the caller turns this
    into a safe tool-error message) rather than crashing the graph.
    """
    spec = authorize_tool(name)
    if not isinstance(raw_args, dict):
        raise ToolArgumentError(f"tool {name!r} arguments must be an object")
    try:
        args = spec.args_model.model_validate(raw_args)
    except Exception as exc:  # pydantic ValidationError and friends
        raise ToolArgumentError(f"invalid arguments for {name!r}: {exc}") from exc
    result = spec.handler(session, args)
    return result[:MAX_TOOL_RESULT_CHARS]
