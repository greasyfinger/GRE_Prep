"""Normalization stage: raw source document -> normalized catalog records.

Separated from acquisition (adapters) and population (importer) so each stage
is independently testable. Normalization is pure and deterministic: the same
input always yields the same records and the same content hash.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

from app.catalog.source_schema import SourceDocument, SourceWord


@dataclass(frozen=True)
class NormalizedDefinition:
    position: int
    part_of_speech: str
    definition: str
    synonyms: tuple[str, ...]
    example: str | None
    content_hash: str


@dataclass(frozen=True)
class NormalizedWord:
    slug: str
    word: str
    normalized: str
    group_number: int
    pronunciation_url: str | None
    definitions: tuple[NormalizedDefinition, ...]
    content_hash: str


@dataclass(frozen=True)
class NormalizedProvenance:
    source: str
    source_version: str
    canonical_url: str
    license: str
    license_url: str
    retrieved_at: datetime
    source_revision: str | None
    normalizer_version: str


@dataclass(frozen=True)
class NormalizedCatalog:
    provenance: NormalizedProvenance
    words: tuple[NormalizedWord, ...] = field(default_factory=tuple)
    content_hash: str = ""


NORMALIZER_VERSION = "catalog-normalizer-1"


def normalize_text(value: str) -> str:
    """Lowercase, NFC-normalize, and collapse surrounding whitespace."""
    return unicodedata.normalize("NFC", value.strip()).lower()


def _hash(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _normalize_word(raw: SourceWord) -> NormalizedWord:
    definitions: list[NormalizedDefinition] = []
    for position, raw_def in enumerate(raw.definitions):
        payload = {
            "part_of_speech": raw_def.part_of_speech,
            "definition": raw_def.definition.strip(),
            "synonyms": sorted(raw_def.synonyms),
            "example": raw_def.example.strip() if raw_def.example else None,
        }
        definitions.append(
            NormalizedDefinition(
                position=position,
                part_of_speech=raw_def.part_of_speech,
                definition=raw_def.definition.strip(),
                synonyms=tuple(raw_def.synonyms),
                example=raw_def.example.strip() if raw_def.example else None,
                content_hash=_hash(payload),
            )
        )
    word_payload = {
        "slug": raw.slug,
        "word": raw.word.strip(),
        "group": raw.group,
        "pronunciation_url": raw.pronunciation_url,
        "definitions": [d.content_hash for d in definitions],
    }
    return NormalizedWord(
        slug=raw.slug,
        word=raw.word.strip(),
        normalized=normalize_text(raw.word),
        group_number=raw.group,
        pronunciation_url=raw.pronunciation_url,
        definitions=tuple(definitions),
        content_hash=_hash(word_payload),
    )


def normalize_catalog(document: SourceDocument) -> NormalizedCatalog:
    """Normalize a validated source document into deterministic records."""
    words = tuple(_normalize_word(w) for w in document.words)
    prov = document.provenance
    provenance = NormalizedProvenance(
        source=prov.source,
        source_version=prov.source_version,
        canonical_url=prov.canonical_url,
        license=prov.license,
        license_url=prov.license_url,
        retrieved_at=prov.retrieved_at,
        source_revision=prov.source_revision,
        normalizer_version=NORMALIZER_VERSION,
    )
    catalog_hash = _hash([w.content_hash for w in words])
    return NormalizedCatalog(provenance=provenance, words=words, content_hash=catalog_hash)
