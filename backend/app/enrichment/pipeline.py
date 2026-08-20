"""Enrichment population pipeline (P4-003).

Persists normalized Wiktionary (etymology + pronunciation) and OEWN (lexical
relations) records into the curated tables, matched to catalog words by
normalized form. Design guarantees:

- **Idempotent**: a word whose enrichment content is unchanged (same combined
  content hash) is skipped; re-running produces no new rows.
- **Resumable**: enrichment is committed per word by the caller between words,
  so an interruption leaves finished words intact. ``resume=True`` skips words
  that already have any enrichment without rehashing, so a long run can be
  continued cheaply.
- **Learner-safe**: only catalog-owned tables are written; scheduler state,
  reviews, sessions, and notes are never touched.
- **Active-only**: inactive (deprecated) words are not enriched.

A coverage report summarizes how much of the catalog has etymology / relations
/ pronunciation and lists the words still missing each.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import (
    CatalogImport,
    Etymology,
    LexicalRelation,
    Pronunciation,
    Source,
    Word,
)
from app.enrichment.oewn import (
    OEWN_HOMEPAGE,
    OEWN_LICENSE,
    OEWN_LICENSE_URL,
    OEWN_SOURCE_NAME,
    NormalizedOewnWord,
    OewnFileAdapter,
    normalize_oewn,
)
from app.enrichment.wiktionary import (
    WIKTIONARY_HOMEPAGE,
    WIKTIONARY_LICENSE,
    WIKTIONARY_LICENSE_URL,
    WIKTIONARY_SOURCE_NAME,
    KaikkiFileAdapter,
    NormalizedWiktionaryWord,
    normalize_wiktionary_entries,
)


@dataclass(frozen=True)
class EnrichmentSources:
    """The normalized enrichment inputs, keyed by normalized word form."""

    source_version: str
    retrieved_at: dt.datetime
    wiktionary: dict[str, NormalizedWiktionaryWord] = field(default_factory=dict)
    oewn: dict[str, NormalizedOewnWord] = field(default_factory=dict)

    @classmethod
    def from_files(
        cls,
        *,
        wiktionary_path: str | Path | None,
        oewn_path: str | Path | None,
        source_version: str,
        retrieved_at: dt.datetime,
    ) -> EnrichmentSources:
        wik: dict[str, NormalizedWiktionaryWord] = {}
        oewn: dict[str, NormalizedOewnWord] = {}
        if wiktionary_path is not None:
            adapter = KaikkiFileAdapter(
                wiktionary_path,
                source_version=source_version,
                retrieved_at=retrieved_at,
            )
            wik = {w.normalized: w for w in normalize_wiktionary_entries(adapter.fetch())}
        if oewn_path is not None:
            oewn_adapter = OewnFileAdapter(oewn_path, retrieved_at=retrieved_at)
            oewn = {w.normalized: w for w in normalize_oewn(oewn_adapter.fetch()).words}
        return cls(
            source_version=source_version,
            retrieved_at=retrieved_at,
            wiktionary=wik,
            oewn=oewn,
        )

    def desired_child_hashes(self, normalized: str) -> frozenset[str]:
        """The set of child-row content hashes a rebuild would produce.

        Idempotency is decided by comparing this to the set currently stored
        for the word (same technique as the catalog importer's per-word diff),
        so both sides use identical hash structures and compare cleanly.
        """
        hashes: set[str] = set()
        wik = self.wiktionary.get(normalized)
        if wik is not None:
            hashes.update(e.content_hash for e in wik.etymologies)
            hashes.update(_pron_hash(normalized, p.ipa, p.audio_url) for p in wik.pronunciations)
        oewn = self.oewn.get(normalized)
        if oewn is not None:
            hashes.update(r.content_hash for r in oewn.relations)
        return frozenset(hashes)

    def has_data_for(self, normalized: str) -> bool:
        return normalized in self.wiktionary or normalized in self.oewn


@dataclass
class EnrichmentResult:
    words_enriched: int = 0
    words_changed: int = 0
    words_skipped_unchanged: int = 0
    words_without_source: int = 0


# --- Source rows -------------------------------------------------------------


def _get_or_create_source(
    session: Session, *, name: str, kind: str, license_: str, license_url: str, homepage: str
) -> Source:
    source = session.scalars(select(Source).where(Source.name == name)).one_or_none()
    if source is None:
        source = Source(
            name=name, kind=kind, license=license_, license_url=license_url, homepage_url=homepage
        )
        session.add(source)
        session.flush()
    return source


def _get_or_create_import(
    session: Session, source: Source, sources: EnrichmentSources, content_hash: str
) -> CatalogImport:
    existing = session.scalars(
        select(CatalogImport)
        .where(CatalogImport.source_id == source.id)
        .where(CatalogImport.content_hash == content_hash)
    ).one_or_none()
    if existing is not None:
        return existing
    import_row = CatalogImport(
        source_id=source.id,
        source_version=sources.source_version,
        content_hash=content_hash,
        normalizer_version="enrichment-pipeline-1",
        retrieved_at=sources.retrieved_at,
        word_count=0,
        status="completed",
    )
    session.add(import_row)
    session.flush()
    return import_row


def _catalog_content_hash(sources: EnrichmentSources) -> str:
    parts = sorted(
        "".join(sorted(sources.desired_child_hashes(k)))
        for k in set(sources.wiktionary) | set(sources.oewn)
    )
    return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()


# --- Population --------------------------------------------------------------


def enrich_all(
    session: Session,
    sources: EnrichmentSources,
    *,
    resume: bool = False,
    limit: int | None = None,
    batch_size: int | None = None,
) -> EnrichmentResult:
    """Enrich active catalog words from the normalized sources.

    The caller owns the transaction; committing between words (or after the
    call) is what makes the operation resumable. Within this function, each
    word's rows are rebuilt atomically before moving on.

    When ``batch_size`` is set, the session is committed after every
    ``batch_size`` words actually enriched, so an interruption mid-run leaves
    the completed words persisted (that is what makes ``--resume`` meaningful).
    A final commit is still the caller's responsibility.
    """
    result = EnrichmentResult()

    catalog_hash = _catalog_content_hash(sources)
    wik_source = _get_or_create_source(
        session,
        name=WIKTIONARY_SOURCE_NAME,
        kind="etymology",
        license_=WIKTIONARY_LICENSE,
        license_url=WIKTIONARY_LICENSE_URL,
        homepage=WIKTIONARY_HOMEPAGE,
    )
    oewn_source = _get_or_create_source(
        session,
        name=OEWN_SOURCE_NAME,
        kind="lexical",
        license_=OEWN_LICENSE,
        license_url=OEWN_LICENSE_URL,
        homepage=OEWN_HOMEPAGE,
    )
    wik_import = _get_or_create_import(session, wik_source, sources, catalog_hash)
    oewn_import = _get_or_create_import(session, oewn_source, sources, catalog_hash)

    words = session.scalars(select(Word).where(Word.is_active.is_(True)).order_by(Word.id)).all()

    processed = 0
    for word in words:
        if limit is not None and processed >= limit:
            break
        normalized = word.normalized
        if not sources.has_data_for(normalized):
            result.words_without_source += 1
            continue

        stored = _stored_child_hashes(session, word.id)
        already_enriched = bool(stored)
        if resume and already_enriched:
            # Cheap resume: assume a previously committed word is complete.
            continue

        desired = sources.desired_child_hashes(normalized)
        if not resume and already_enriched and stored == desired:
            result.words_skipped_unchanged += 1
            continue

        _rebuild_word_enrichment(
            session,
            word,
            sources,
            wik_import_id=wik_import.id,
            oewn_import_id=oewn_import.id,
        )
        if already_enriched:
            result.words_changed += 1
        result.words_enriched += 1
        processed += 1

        # Persist finished words in batches so an interruption is recoverable.
        if batch_size is not None and batch_size > 0 and processed % batch_size == 0:
            session.commit()

    return result


def _stored_child_hashes(session: Session, word_id: int) -> frozenset[str]:
    """The set of enrichment child-row content hashes currently stored.

    Compared against :meth:`EnrichmentSources.desired_child_hashes` to decide
    whether a re-run would change anything (identical structure on both sides).
    An empty set means the word has no enrichment yet.
    """
    ety = session.scalars(select(Etymology.content_hash).where(Etymology.word_id == word_id)).all()
    rel = session.scalars(
        select(LexicalRelation.content_hash).where(LexicalRelation.word_id == word_id)
    ).all()
    pron = session.scalars(
        select(Pronunciation.content_hash).where(Pronunciation.word_id == word_id)
    ).all()
    return frozenset([*ety, *rel, *pron])


def _rebuild_word_enrichment(
    session: Session,
    word: Word,
    sources: EnrichmentSources,
    *,
    wik_import_id: int,
    oewn_import_id: int,
) -> None:
    """Replace a word's enrichment rows from the normalized sources.

    Enrichment rows are catalog-owned (not learner state), so clearing and
    rebuilding them keeps them in sync with the source and makes re-runs
    idempotent.
    """
    word.etymologies.clear()
    word.pronunciations.clear()
    word.relations.clear()
    session.flush()

    wik = sources.wiktionary.get(word.normalized)
    if wik is not None:
        if wik.lemma and not word.pronunciation_url:
            pass  # lemma is informational; never overwrites catalog fields
        for ety in wik.etymologies:
            session.add(
                Etymology(
                    word_id=word.id,
                    import_id=wik_import_id,
                    lemma=wik.lemma,
                    text=ety.text,
                    source_name=ety.source_name,
                    source_version=ety.source_version,
                    canonical_url=ety.canonical_url,
                    license=ety.license,
                    license_url=ety.license_url,
                    retrieved_at=ety.retrieved_at,
                    source_revision=ety.source_revision,
                    content_hash=ety.content_hash,
                    normalizer_version=ety.normalizer_version,
                )
            )
        for pron in wik.pronunciations:
            session.add(
                Pronunciation(
                    word_id=word.id,
                    import_id=wik_import_id,
                    ipa=pron.ipa,
                    audio_url=pron.audio_url,
                    tags=json.dumps(list(pron.tags)) if pron.tags else None,
                    source_name=WIKTIONARY_SOURCE_NAME,
                    source_version=sources.source_version,
                    canonical_url=f"https://en.wiktionary.org/wiki/{word.normalized}",
                    license=WIKTIONARY_LICENSE,
                    license_url=WIKTIONARY_LICENSE_URL,
                    retrieved_at=sources.retrieved_at,
                    source_revision=None,
                    content_hash=_pron_hash(word.normalized, pron.ipa, pron.audio_url),
                    normalizer_version="wiktionary-normalizer-1",
                )
            )

    oewn = sources.oewn.get(word.normalized)
    if oewn is not None:
        # Resolve relation targets to catalog words when present.
        for rel in oewn.relations:
            target = session.scalars(
                select(Word)
                .where(Word.normalized == rel.target_lemma.strip().lower())
                .where(Word.is_active.is_(True))
                .limit(1)
            ).first()
            session.add(
                LexicalRelation(
                    word_id=word.id,
                    target_word_id=target.id if target else None,
                    import_id=oewn_import_id,
                    kind=rel.kind,
                    target_lemma=rel.target_lemma,
                    source_name=rel.source_name,
                    source_version=rel.source_version,
                    canonical_url=rel.canonical_url,
                    license=rel.license,
                    license_url=rel.license_url,
                    retrieved_at=rel.retrieved_at,
                    source_revision=rel.source_revision,
                    content_hash=rel.content_hash,
                    normalizer_version=rel.normalizer_version,
                )
            )
    session.flush()


def _pron_hash(normalized: str, ipa: str | None, audio_url: str | None) -> str:
    payload = {"word": normalized, "ipa": ipa, "audio": audio_url}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


# --- Coverage report ---------------------------------------------------------


@dataclass(frozen=True)
class CoverageReport:
    total_words: int
    with_etymology: int
    with_relations: int
    with_pronunciation: int
    missing_etymology: list[str]
    missing_relations: list[str]
    generated_at: dt.datetime

    @property
    def etymology_coverage(self) -> float:
        return self.with_etymology / self.total_words if self.total_words else 0.0

    @property
    def relations_coverage(self) -> float:
        return self.with_relations / self.total_words if self.total_words else 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "generated_at": self.generated_at.isoformat(),
            "total_words": self.total_words,
            "with_etymology": self.with_etymology,
            "with_relations": self.with_relations,
            "with_pronunciation": self.with_pronunciation,
            "etymology_coverage": round(self.etymology_coverage, 4),
            "relations_coverage": round(self.relations_coverage, 4),
            "missing_etymology": self.missing_etymology,
            "missing_relations": self.missing_relations,
        }


def enrichment_coverage(session: Session, *, now: dt.datetime | None = None) -> CoverageReport:
    """Summarize enrichment coverage over active catalog words."""
    words = session.scalars(select(Word).where(Word.is_active.is_(True)).order_by(Word.slug)).all()
    with_ety = 0
    with_rel = 0
    with_pron = 0
    missing_ety: list[str] = []
    missing_rel: list[str] = []
    for word in words:
        has_ety = bool(word.etymologies)
        has_rel = bool(word.relations)
        has_pron = bool(word.pronunciations)
        with_ety += 1 if has_ety else 0
        with_rel += 1 if has_rel else 0
        with_pron += 1 if has_pron else 0
        if not has_ety:
            missing_ety.append(word.slug)
        if not has_rel:
            missing_rel.append(word.slug)
    return CoverageReport(
        total_words=len(words),
        with_etymology=with_ety,
        with_relations=with_rel,
        with_pronunciation=with_pron,
        missing_etymology=missing_ety,
        missing_relations=missing_rel,
        generated_at=now or dt.datetime.now(dt.UTC),
    )
