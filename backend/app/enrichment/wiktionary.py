"""Wiktionary/Kaikki enrichment: acquisition + normalization (P4-001).

We consume a pinned Kaikki/Wiktextract-style JSONL snapshot (``docs/SOURCES.md``
-> Etymology and pronunciation). Each line is one word/POS/language entry. This
module:

- **acquires** the snapshot from a local file, validating each line against a
  permissive Kaikki schema (a malformed line aborts before any normalization);
- **normalizes** the English entries into deterministic per-word records that
  aggregate one-or-more etymology texts (by part of speech) and pronunciation
  (IPA + audio) with full CC BY-SA provenance.

English Wiktionary content is CC BY-SA 4.0. ShareAlike-derived text (the
etymology prose) is kept distinguishable from first-party/generated prose by
carrying its own provenance and license on every record.

No network access and no third-party dataset are required: the committed
fixture is original data authored in the Kaikki shape.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

# --- Source identity & license (English Wiktionary via Kaikki) --------------

WIKTIONARY_SOURCE_NAME = "English Wiktionary (Kaikki)"
WIKTIONARY_LICENSE = "CC-BY-SA-4.0"
WIKTIONARY_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
WIKTIONARY_HOMEPAGE = "https://kaikki.org/dictionary/English/"
NORMALIZER_VERSION = "wiktionary-normalizer-1"

_ENGLISH_LANGS = frozenset({"english", "en"})


# --- Acquisition schema ------------------------------------------------------


class KaikkiSound(BaseModel):
    """One pronunciation record: an IPA string and/or an audio file."""

    model_config = ConfigDict(extra="ignore")

    ipa: str | None = None
    audio: str | None = None
    ogg_url: str | None = None
    mp3_url: str | None = None
    tags: list[str] = Field(default_factory=list)

    @property
    def audio_url(self) -> str | None:
        """Prefer a directly playable URL; fall back to any provided one."""
        return self.ogg_url or self.mp3_url


class KaikkiFormOf(BaseModel):
    model_config = ConfigDict(extra="ignore")

    word: str | None = None


class KaikkiSense(BaseModel):
    model_config = ConfigDict(extra="ignore")

    glosses: list[str] = Field(default_factory=list)
    form_of: list[KaikkiFormOf] = Field(default_factory=list)


class KaikkiEntry(BaseModel):
    """One raw Kaikki line: a word in a language with a part of speech.

    Kept permissive (``extra="ignore"``) because real Kaikki lines carry many
    fields we do not use; only the enrichment-relevant fields are declared.
    """

    model_config = ConfigDict(extra="ignore")

    word: str = Field(min_length=1)
    pos: str | None = None
    lang: str | None = None
    lang_code: str | None = None
    page_id: int | None = None
    etymology_text: str | None = None
    sounds: list[KaikkiSound] = Field(default_factory=list)
    senses: list[KaikkiSense] = Field(default_factory=list)

    # Snapshot-level provenance, stamped by the adapter at fetch time (the raw
    # Kaikki line carries no version/retrieval metadata of its own).
    source_version: str = ""
    retrieved_at: dt.datetime = dt.datetime(1970, 1, 1, tzinfo=dt.UTC)

    def is_english(self) -> bool:
        lang = (self.lang or self.lang_code or "").strip().lower()
        return lang in _ENGLISH_LANGS

    def source_lemma(self) -> str | None:
        """A source-declared lemma (``form_of``), or ``None``.

        Never guessed: only returned when the upstream entry explicitly marks
        this word as a form of another (``docs/SOURCES.md`` -> lemma fallback
        must be source-supported only).
        """
        for sense in self.senses:
            for fo in sense.form_of:
                if fo.word and fo.word.strip():
                    return fo.word.strip()
        return None


class KaikkiFileAdapter:
    """Reads and validates a Kaikki JSONL snapshot from a local file.

    Validation happens here (per line) so a malformed snapshot is rejected
    before any normalization or database work begins, mirroring the catalog's
    :class:`~app.catalog.adapters.FileCatalogAdapter`.
    """

    name = "kaikki-file"

    def __init__(
        self,
        path: str | Path,
        *,
        source_version: str,
        retrieved_at: dt.datetime,
    ) -> None:
        self.path = Path(path)
        self.source_version = source_version
        if retrieved_at.tzinfo is None:
            raise ValueError("retrieved_at must be timezone-aware")
        self.retrieved_at = retrieved_at.astimezone(dt.UTC)

    def fetch(self) -> list[KaikkiEntry]:
        entries: list[KaikkiEntry] = []
        with self.path.open(encoding="utf-8") as handle:
            for lineno, raw in enumerate(handle, start=1):
                line = raw.strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Malformed JSON in {self.path.name} line {lineno}: {exc}"
                    ) from exc
                entry = KaikkiEntry.model_validate(payload)
                # Stamp snapshot provenance so normalization is self-contained.
                entry.source_version = self.source_version
                entry.retrieved_at = self.retrieved_at
                entries.append(entry)
        return entries


# --- Normalized records ------------------------------------------------------


@dataclass(frozen=True)
class NormalizedEtymology:
    part_of_speech: str
    text: str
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
class NormalizedPronunciation:
    ipa: str | None
    audio_url: str | None
    tags: tuple[str, ...]


@dataclass(frozen=True)
class NormalizedWiktionaryWord:
    normalized: str
    word: str
    language: str
    lemma: str | None
    etymologies: tuple[NormalizedEtymology, ...] = field(default_factory=tuple)
    pronunciations: tuple[NormalizedPronunciation, ...] = field(default_factory=tuple)
    content_hash: str = ""

    @property
    def has_etymology(self) -> bool:
        return bool(self.etymologies)


def _normalize_text(value: str) -> str:
    return unicodedata.normalize("NFC", value.strip()).lower()


def _hash(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _canonical_url(word: str) -> str:
    # Wiktionary page URLs use the surface form with spaces as underscores.
    return f"https://en.wiktionary.org/wiki/{word.strip().replace(' ', '_')}"


def normalize_wiktionary_entries(
    entries: Iterable[KaikkiEntry],
) -> Iterator[NormalizedWiktionaryWord]:
    """Group English Kaikki entries by word into deterministic records.

    Multiple etymology/POS rows for the same word are aggregated; the Italian
    (or any non-English) rows are dropped so English enrichment stays clean.
    Output ordering is stable (sorted by normalized form) for determinism.
    """
    # Preserve first-seen order per normalized word while aggregating.
    grouped: dict[str, list[KaikkiEntry]] = {}
    for entry in entries:
        if not entry.is_english():
            continue
        grouped.setdefault(_normalize_text(entry.word), []).append(entry)

    for normalized in sorted(grouped):
        rows = grouped[normalized]
        surface = rows[0].word.strip()
        canonical = _canonical_url(surface)
        source_version = rows[0].source_version
        retrieved_at = rows[0].retrieved_at

        etymologies: list[NormalizedEtymology] = []
        pronunciations: list[NormalizedPronunciation] = []
        lemma: str | None = None
        seen_ety: set[tuple[str, str]] = set()
        seen_pron: set[tuple[str | None, str | None]] = set()

        for row in rows:
            if lemma is None:
                lemma = row.source_lemma()
            if row.etymology_text and row.etymology_text.strip():
                pos = (row.pos or "unknown").strip().lower()
                text = row.etymology_text.strip()
                dedup_key = (pos, text)
                if dedup_key not in seen_ety:
                    seen_ety.add(dedup_key)
                    revision = str(row.page_id) if row.page_id is not None else None
                    payload = {
                        "word": normalized,
                        "pos": pos,
                        "text": text,
                        "source": WIKTIONARY_SOURCE_NAME,
                        "source_version": source_version,
                        "revision": revision,
                    }
                    etymologies.append(
                        NormalizedEtymology(
                            part_of_speech=pos,
                            text=text,
                            source_name=WIKTIONARY_SOURCE_NAME,
                            source_version=source_version,
                            canonical_url=canonical,
                            license=WIKTIONARY_LICENSE,
                            license_url=WIKTIONARY_LICENSE_URL,
                            retrieved_at=retrieved_at,
                            source_revision=revision,
                            content_hash=_hash(payload),
                            normalizer_version=NORMALIZER_VERSION,
                        )
                    )
            for sound in row.sounds:
                key = (sound.ipa, sound.audio_url)
                if key == (None, None) or key in seen_pron:
                    continue
                seen_pron.add(key)
                pronunciations.append(
                    NormalizedPronunciation(
                        ipa=sound.ipa,
                        audio_url=sound.audio_url,
                        tags=tuple(sound.tags),
                    )
                )

        word_payload = {
            "normalized": normalized,
            "lemma": lemma,
            "etymologies": [e.content_hash for e in etymologies],
            "pronunciations": [(p.ipa, p.audio_url) for p in pronunciations],
        }
        yield NormalizedWiktionaryWord(
            normalized=normalized,
            word=surface,
            language="English",
            lemma=lemma,
            etymologies=tuple(etymologies),
            pronunciations=tuple(pronunciations),
            content_hash=_hash(word_payload),
        )
