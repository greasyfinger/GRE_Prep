"""Source-neutral contract for raw vocabulary catalog input.

This schema describes the *raw* shape a catalog source adapter must produce
before normalization. It intentionally mirrors the fields documented in
``docs/SOURCES.md`` (word, slug, group, pronunciation URL, definitions with
part of speech / definition / example / synonyms) while remaining independent
of any single upstream provider.

Validation here is a contract gate: fixtures and adapter output are checked
against these models so importer failure paths (malformed / duplicate input)
are exercised deterministically without touching any third-party dataset.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Grammatical parts of speech accepted by the raw contract. Kept permissive
# enough for real dictionaries but closed so typos fail the contract gate.
ALLOWED_PARTS_OF_SPEECH = frozenset(
    {
        "noun",
        "verb",
        "adjective",
        "adverb",
        "pronoun",
        "preposition",
        "conjunction",
        "interjection",
        "phrase",
    }
)


class SourceProvenance(BaseModel):
    """Provenance envelope attached to every raw catalog document.

    Every factual record must be traceable to a source, version, license, and
    retrieval time (``docs/SOURCES.md`` -> Normalized provenance).
    """

    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, description="Human-readable source name.")
    source_version: str = Field(min_length=1, description="Snapshot/version id.")
    canonical_url: str = Field(min_length=1, description="Canonical source URL.")
    license: str = Field(min_length=1, description="License identifier, e.g. CC-BY-SA-4.0.")
    license_url: str = Field(min_length=1, description="License URL.")
    retrieved_at: datetime = Field(description="UTC retrieval timestamp.")
    source_revision: str | None = Field(
        default=None, description="Upstream revision/page id when available."
    )
    normalizer_version: str = Field(
        min_length=1, description="Version of the normalizer/extractor."
    )

    @field_validator("canonical_url", "license_url")
    @classmethod
    def _looks_like_url(cls, value: str) -> str:
        if not (value.startswith("http://") or value.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        return value


class SourceDefinition(BaseModel):
    """One sense of a word as delivered by the raw source."""

    model_config = ConfigDict(extra="forbid")

    part_of_speech: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    example: str | None = None
    synonyms: list[str] = Field(default_factory=list)

    @field_validator("part_of_speech")
    @classmethod
    def _known_pos(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in ALLOWED_PARTS_OF_SPEECH:
            raise ValueError(
                f"Unknown part of speech {value!r}; allowed: {sorted(ALLOWED_PARTS_OF_SPEECH)}"
            )
        return normalized

    @field_validator("synonyms")
    @classmethod
    def _clean_synonyms(cls, value: list[str]) -> list[str]:
        cleaned = [s.strip() for s in value if s and s.strip()]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("Duplicate synonyms within one definition")
        return cleaned


class SourceWord(BaseModel):
    """A single vocabulary entry in the raw source document."""

    model_config = ConfigDict(extra="forbid")

    word: str = Field(min_length=1)
    slug: str = Field(min_length=1, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    group: int = Field(ge=1, description="1-based group/chapter number.")
    pronunciation_url: str | None = None
    definitions: list[SourceDefinition] = Field(min_length=1)

    @field_validator("word")
    @classmethod
    def _non_blank_word(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("word must not be blank")
        return stripped

    @field_validator("pronunciation_url")
    @classmethod
    def _pron_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not (value.startswith("http://") or value.startswith("https://")):
            raise ValueError("pronunciation_url must start with http:// or https://")
        return value


class SourceDocument(BaseModel):
    """Top-level raw document: provenance envelope plus word records.

    Duplicate *normalized* words are permitted here (e.g. a word appearing in
    two different groups, per ``docs/SOURCES.md``). What is rejected is the
    same ``slug`` appearing twice, which would make records unaddressable.
    """

    model_config = ConfigDict(extra="forbid")

    provenance: SourceProvenance
    words: list[SourceWord] = Field(min_length=1)

    @field_validator("words")
    @classmethod
    def _unique_slugs(cls, value: list[SourceWord]) -> list[SourceWord]:
        slugs = [w.slug for w in value]
        duplicates = sorted({s for s in slugs if slugs.count(s) > 1})
        if duplicates:
            raise ValueError(f"Duplicate slugs are not allowed: {duplicates}")
        return value

    def normalized_word_count(self) -> int:
        """Number of distinct normalized (lowercased) words."""
        return len({w.word.strip().lower() for w in self.words})
