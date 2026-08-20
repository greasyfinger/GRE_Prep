"""Open English WordNet enrichment: acquisition + normalization (P4-002).

We consume a pinned OEWN 2025 JSON release (``docs/SOURCES.md`` -> Lexical
relationships). This module:

- **acquires** the release from a local file, validating its lexicon metadata,
  entries, and synsets (a missing lexicon block aborts before normalization);
- **normalizes** each lemma into per-sense records (synset id, POS, definition,
  examples) plus deduplicated lexical relations (synonym / antonym / hypernym /
  hyponym / related) resolved to target lemmas, all carrying full provenance.

OEWN is CC BY 4.0 and derives from Princeton WordNet, so **both** attributions
are required and are surfaced on the normalized result. Relations preserve
sense/POS ambiguity: a lemma with multiple synsets keeps every sense.

No ``wn`` package and no network access are needed — the committed fixture is
original data in the OEWN JSON-release shape.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

# --- Source identity, license, and required attributions --------------------

OEWN_SOURCE_NAME = "Open English WordNet"
OEWN_LICENSE = "CC-BY-4.0"
OEWN_LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
OEWN_HOMEPAGE = "https://en-word.net/"
NORMALIZER_VERSION = "oewn-normalizer-1"

# OEWN is a descendant of Princeton WordNet; its notice must accompany any use
# (docs/SOURCES.md -> "Preserve the Princeton WordNet notice").
PRINCETON_WORDNET_NOTICE = (
    "WordNet 3.0 Copyright 2006 by Princeton University. All rights reserved. "
    "Open English WordNet is derived from Princeton WordNet."
)

# OEWN relation types -> our normalized RelationKind values. Only the relation
# kinds our model represents are kept; unknown types are ignored.
_RELATION_MAP = {
    "hypernym": "hypernym",
    "hyponym": "hyponym",
    "antonym": "antonym",
    "similar": "related",
    "also": "related",
    "related": "related",
}


# --- Acquisition schema ------------------------------------------------------


class OewnLexicon(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    version: str = Field(min_length=1)
    language: str = "en"
    license: str = ""
    url: str = OEWN_HOMEPAGE
    citation: str = ""


class OewnSenseRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    synset: str


class OewnEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    lemma: str = Field(min_length=1)
    pos: str = Field(min_length=1)
    senses: list[OewnSenseRef] = Field(default_factory=list)


class OewnRelation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # ``relType`` mirrors the OEWN JSON field name verbatim.
    relType: str
    target: str


class OewnSynset(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    pos: str
    definition: str = ""
    examples: list[str] = Field(default_factory=list)
    members: list[str] = Field(default_factory=list)
    relations: list[OewnRelation] = Field(default_factory=list)


class OewnRelease(BaseModel):
    """Top-level OEWN JSON release document.

    ``retrieved_at`` is snapshot-level provenance stamped by the adapter at
    fetch time (the raw release JSON carries no retrieval metadata of its own).
    """

    model_config = ConfigDict(extra="ignore")

    lexicon: OewnLexicon
    entries: list[OewnEntry] = Field(default_factory=list)
    synsets: list[OewnSynset] = Field(default_factory=list)
    retrieved_at: dt.datetime = dt.datetime(1970, 1, 1, tzinfo=dt.UTC)


class OewnFileAdapter:
    """Reads and validates an OEWN JSON release from a local file."""

    name = "oewn-file"

    def __init__(self, path: str | Path, *, retrieved_at: dt.datetime) -> None:
        self.path = Path(path)
        if retrieved_at.tzinfo is None:
            raise ValueError("retrieved_at must be timezone-aware")
        self.retrieved_at = retrieved_at.astimezone(dt.UTC)

    def fetch(self) -> OewnRelease:
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        # Validation: a missing lexicon block or malformed entry raises here,
        # before any normalization or DB work.
        release = OewnRelease.model_validate(raw)
        release.retrieved_at = self.retrieved_at
        return release


# --- Part-of-speech expansion ------------------------------------------------

_POS_NAMES = {
    "n": "noun",
    "v": "verb",
    "a": "adjective",
    "s": "adjective",  # adjective satellite
    "r": "adverb",
}


def _pos_name(code: str) -> str:
    return _POS_NAMES.get(code.strip().lower(), code.strip().lower())


# --- Normalized records ------------------------------------------------------


@dataclass(frozen=True)
class NormalizedSense:
    synset_id: str
    part_of_speech: str
    definition: str
    examples: tuple[str, ...]


@dataclass(frozen=True)
class NormalizedRelation:
    kind: str  # synonym | antonym | hypernym | hyponym | related
    target_lemma: str
    source_name: str
    source_version: str
    canonical_url: str
    license: str
    license_url: str
    retrieved_at: dt.datetime
    source_revision: str | None
    content_hash: str
    normalizer_version: str


@dataclass(frozen=True)
class NormalizedOewnWord:
    normalized: str
    word: str
    senses: tuple[NormalizedSense, ...] = field(default_factory=tuple)
    relations: tuple[NormalizedRelation, ...] = field(default_factory=tuple)
    content_hash: str = ""


@dataclass(frozen=True)
class NormalizedOewn:
    dataset_version: str
    license: str
    license_url: str
    attribution: str
    princeton_notice: str
    words: tuple[NormalizedOewnWord, ...] = field(default_factory=tuple)


def _normalize_text(value: str) -> str:
    return unicodedata.normalize("NFC", value.strip()).lower()


def _hash(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _canonical_url(synset_id: str) -> str:
    return f"https://en-word.net/id/{synset_id}"


def normalize_oewn(release: OewnRelease) -> NormalizedOewn:
    """Normalize an OEWN release into per-lemma senses and relations.

    Sense/POS ambiguity is preserved (one sense per (lemma, synset)). Relations
    are: synonyms (synset co-members) plus mapped synset relations resolved to
    their target synsets' member lemmas. Every relation is deduplicated on
    (kind, target_lemma) and carries full provenance.
    """
    lexicon = release.lexicon
    synsets = {s.id: s for s in release.synsets}
    version = lexicon.version
    retrieved_at = release.retrieved_at

    prov_common = {
        "source_name": OEWN_SOURCE_NAME,
        "source_version": version,
        "license": OEWN_LICENSE,
        "license_url": OEWN_LICENSE_URL,
        "retrieved_at": retrieved_at,
        "normalizer_version": NORMALIZER_VERSION,
    }

    words: list[NormalizedOewnWord] = []
    for entry in sorted(release.entries, key=lambda e: (_normalize_text(e.lemma), e.pos)):
        normalized = _normalize_text(entry.lemma)
        senses: list[NormalizedSense] = []
        relations: list[NormalizedRelation] = []
        seen_rel: set[tuple[str, str]] = set()

        for sense_ref in entry.senses:
            synset = synsets.get(sense_ref.synset)
            if synset is None:
                continue
            senses.append(
                NormalizedSense(
                    synset_id=synset.id,
                    part_of_speech=_pos_name(synset.pos),
                    definition=synset.definition.strip(),
                    examples=tuple(e.strip() for e in synset.examples if e.strip()),
                )
            )
            canonical = _canonical_url(synset.id)

            # Synonyms: other members of the same synset.
            for member in synset.members:
                target = member.strip()
                if _normalize_text(target) == normalized:
                    continue
                _add_relation(
                    relations,
                    seen_rel,
                    kind="synonym",
                    target_lemma=target,
                    canonical_url=canonical,
                    source_revision=synset.id,
                    prov_common=prov_common,
                )

            # Mapped synset relations resolved to target member lemmas.
            for rel in synset.relations:
                kind = _RELATION_MAP.get(rel.relType.strip().lower())
                if kind is None:
                    continue
                target_synset = synsets.get(rel.target)
                targets = (
                    target_synset.members
                    if target_synset is not None
                    else _lemma_from_id(rel.target)
                )
                for member in targets:
                    target = member.strip()
                    if not target or _normalize_text(target) == normalized:
                        continue
                    _add_relation(
                        relations,
                        seen_rel,
                        kind=kind,
                        target_lemma=target,
                        canonical_url=canonical,
                        source_revision=synset.id,
                        prov_common=prov_common,
                    )

        word_payload = {
            "normalized": normalized,
            "senses": [(s.synset_id, s.definition) for s in senses],
            "relations": sorted((r.kind, r.target_lemma) for r in relations),
        }
        words.append(
            NormalizedOewnWord(
                normalized=normalized,
                word=entry.lemma.strip(),
                senses=tuple(senses),
                relations=tuple(relations),
                content_hash=_hash(word_payload),
            )
        )

    return NormalizedOewn(
        dataset_version=version,
        license=OEWN_LICENSE,
        license_url=OEWN_LICENSE_URL,
        attribution=(f"{lexicon.label} {version} ({lexicon.citation}). Licensed under CC BY 4.0."),
        princeton_notice=PRINCETON_WORDNET_NOTICE,
        words=tuple(words),
    )


def _add_relation(
    relations: list[NormalizedRelation],
    seen: set[tuple[str, str]],
    *,
    kind: str,
    target_lemma: str,
    canonical_url: str,
    source_revision: str,
    prov_common: dict[str, object],
) -> None:
    dedup = (kind, _normalize_text(target_lemma))
    if dedup in seen:
        return
    seen.add(dedup)
    payload = {"kind": kind, "target": target_lemma, "synset": source_revision}
    relations.append(
        NormalizedRelation(
            kind=kind,
            target_lemma=target_lemma,
            canonical_url=canonical_url,
            source_revision=source_revision,
            content_hash=_hash(payload),
            source_name=str(prov_common["source_name"]),
            source_version=str(prov_common["source_version"]),
            license=str(prov_common["license"]),
            license_url=str(prov_common["license_url"]),
            retrieved_at=prov_common["retrieved_at"],  # type: ignore[arg-type]
            normalizer_version=str(prov_common["normalizer_version"]),
        )
    )


def _lemma_from_id(identifier: str) -> list[str]:
    """Best-effort lemma from a bare id like ``oewn-imprudent-a-1``.

    Only used when a relation target synset is not present in the release; the
    lemma segment is source-provided (part of the id), not fabricated.
    """
    parts = identifier.split("-")
    if len(parts) >= 3 and parts[0] == "oewn":
        return [parts[1]]
    return []
