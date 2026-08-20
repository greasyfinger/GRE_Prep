"""Minimal, safe per-request tutor context (P4-004).

Builds a compact context object for one word from curated definitions and
sourced enrichment only. It deliberately excludes:

- learner review history, ratings, and scheduler/progress state;
- learner notes;
- other catalog words;
- any secret/configuration.

Provenance is preserved by keeping curated and sourced fields separate and by
exposing the source content hashes so a generated answer can cite them. The
context never contains pre-generated tutor prose — the model writes that.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.catalog.models import Word

# Re-exported so callers version context and prompt together.
PROMPT_VERSION = "tutor-prompt-1"


class ContextDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    part_of_speech: str
    definition: str
    synonyms: list[str] = Field(default_factory=list)
    source_name: str
    license: str


class ContextEtymology(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    lemma: str | None = None
    source_name: str
    canonical_url: str
    license: str


class ContextRelation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    target_lemma: str
    source_name: str
    license: str


class TutorContext(BaseModel):
    """The full per-request context handed to the tutor graph.

    Fields are partitioned by provenance: ``definitions`` are curated/imported;
    ``etymologies`` and ``relations`` are sourced enrichment. There is no field
    for generated prose.
    """

    model_config = ConfigDict(extra="forbid")

    word_id: int
    word: str
    prompt_version: str = PROMPT_VERSION
    definitions: list[ContextDefinition] = Field(default_factory=list)
    etymologies: list[ContextEtymology] = Field(default_factory=list)
    relations: list[ContextRelation] = Field(default_factory=list)
    source_hashes: list[str] = Field(default_factory=list)

    @property
    def has_verified_etymology(self) -> bool:
        return bool(self.etymologies)

    def render_prompt_context(self) -> str:
        """A compact, deterministic textual context for the prompt.

        Deterministic (stable ordering, no timestamps) so identical inputs
        cache to the same key, and bounded in size so it never dumps the DB.
        """
        lines: list[str] = [f"WORD: {self.word}"]
        for i, d in enumerate(self.definitions, start=1):
            syn = f" (synonyms: {', '.join(d.synonyms)})" if d.synonyms else ""
            lines.append(f"DEFINITION {i} [{d.part_of_speech}] (curated): {d.definition}{syn}")
        if self.etymologies:
            for e in self.etymologies:
                lines.append(f"ETYMOLOGY (sourced, {e.source_name}): {e.text}")
        else:
            lines.append("ETYMOLOGY: No verified etymology available.")
        if self.relations:
            grouped: dict[str, list[str]] = {}
            for r in self.relations:
                grouped.setdefault(r.kind, []).append(r.target_lemma)
            for kind in sorted(grouped):
                lines.append(f"{kind.upper()} (sourced): {', '.join(sorted(grouped[kind]))}")
        return "\n".join(lines)


def build_tutor_context(session: Session, word_id: int) -> TutorContext:
    """Assemble the minimal safe context for a single word.

    Raises ``LookupError`` if the word does not exist.
    """
    word = session.get(Word, word_id)
    if word is None:
        raise LookupError(f"word {word_id} not found")

    definitions = [
        ContextDefinition(
            part_of_speech=d.part_of_speech,
            definition=d.definition,
            synonyms=json.loads(d.synonyms) if d.synonyms else [],
            source_name=d.source_name,
            license=d.license,
        )
        for d in word.definitions
    ]
    etymologies = [
        ContextEtymology(
            text=e.text,
            lemma=e.lemma,
            source_name=e.source_name,
            canonical_url=e.canonical_url,
            license=e.license,
        )
        for e in word.etymologies
    ]
    relations = [
        ContextRelation(
            kind=r.kind,
            target_lemma=r.target_lemma,
            source_name=r.source_name,
            license=r.license,
        )
        for r in word.relations
    ]

    # Source hashes (curated + sourced) so a generated answer can cite them.
    source_hashes: list[str] = []
    source_hashes.extend(d.content_hash for d in word.definitions)
    source_hashes.extend(e.content_hash for e in word.etymologies)
    source_hashes.extend(r.content_hash for r in word.relations)

    return TutorContext(
        word_id=word.id,
        word=word.word,
        definitions=definitions,
        etymologies=etymologies,
        relations=relations,
        source_hashes=sorted(set(source_hashes)),
    )
