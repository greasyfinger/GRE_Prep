"""Population stage: persist a normalized catalog into the database.

Guarantees (P2-002 acceptance):

- **Deterministic**: importing the same fixture yields the same rows.
- **Idempotent**: re-importing unchanged data makes no material change and
  never duplicates words/definitions.
- **All-or-nothing**: population runs in a single transaction; malformed input
  is rejected during acquisition/validation, before any writes.
- **Inactivation, not deletion**: words present before but absent from the new
  import are marked ``is_active = False`` (learner state is preserved).
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.adapters import CatalogSourceAdapter
from app.catalog.models import CatalogImport, Definition, Example, Source, Word
from app.catalog.normalize import (
    NormalizedCatalog,
    NormalizedWord,
    normalize_catalog,
)


@dataclass
class ImportResult:
    source_id: int
    import_id: int
    created_words: int
    updated_words: int
    reactivated_words: int
    deactivated_words: int
    unchanged: bool

    @property
    def total_active(self) -> int:
        return self.created_words + self.updated_words + self.reactivated_words


def _get_or_create_source(session: Session, catalog: NormalizedCatalog) -> Source:
    prov = catalog.provenance
    source = session.scalars(select(Source).where(Source.name == prov.source)).one_or_none()
    if source is None:
        source = Source(
            name=prov.source,
            kind="catalog",
            license=prov.license,
            license_url=prov.license_url,
            homepage_url=prov.canonical_url,
        )
        session.add(source)
        session.flush()
    else:
        # Keep license metadata current with the latest snapshot.
        source.license = prov.license
        source.license_url = prov.license_url
    return source


def _provenance_kwargs(catalog: NormalizedCatalog, content_hash: str) -> dict[str, object]:
    prov = catalog.provenance
    return {
        "source_name": prov.source,
        "source_version": prov.source_version,
        "canonical_url": prov.canonical_url,
        "license": prov.license,
        "license_url": prov.license_url,
        "retrieved_at": prov.retrieved_at,
        "source_revision": prov.source_revision,
        "content_hash": content_hash,
        "normalizer_version": prov.normalizer_version,
    }


def _rebuild_children(
    session: Session,
    word: Word,
    normalized: NormalizedWord,
    catalog: NormalizedCatalog,
    import_id: int,
) -> None:
    """Replace a word's definitions/examples from the normalized record.

    Children are catalog-owned (not learner state), so rebuilding them on each
    import is safe and keeps definitions in sync with the source.
    """
    word.definitions.clear()
    word.examples.clear()
    session.flush()

    for norm_def in normalized.definitions:
        definition = Definition(
            word_id=word.id,
            import_id=import_id,
            position=norm_def.position,
            part_of_speech=norm_def.part_of_speech,
            definition=norm_def.definition,
            synonyms=json.dumps(list(norm_def.synonyms)) if norm_def.synonyms else None,
            **_provenance_kwargs(catalog, norm_def.content_hash),
        )
        session.add(definition)
        session.flush()
        if norm_def.example:
            session.add(
                Example(
                    word_id=word.id,
                    definition_id=definition.id,
                    import_id=import_id,
                    text=norm_def.example,
                    **_provenance_kwargs(catalog, norm_def.content_hash),
                )
            )


def populate(session: Session, catalog: NormalizedCatalog) -> ImportResult:
    """Populate the database from a normalized catalog within one transaction."""
    source = _get_or_create_source(session, catalog)

    # Idempotency short-circuit: an identical snapshot (same content hash) that
    # was already imported makes no changes.
    existing_import = session.scalars(
        select(CatalogImport)
        .where(CatalogImport.source_id == source.id)
        .where(CatalogImport.content_hash == catalog.content_hash)
    ).one_or_none()
    already_imported = existing_import is not None

    import_row = CatalogImport(
        source_id=source.id,
        source_version=catalog.provenance.source_version,
        content_hash=catalog.content_hash,
        normalizer_version=catalog.provenance.normalizer_version,
        retrieved_at=catalog.provenance.retrieved_at,
        word_count=len(catalog.words),
        status="completed",
    )
    # Reuse the existing import row identity on a pure re-import so the unique
    # (source, content_hash) constraint is respected and imports stay idempotent.
    if already_imported:
        import_row = existing_import  # type: ignore[assignment]
    else:
        session.add(import_row)
    session.flush()

    existing_words = {
        w.slug: w for w in session.scalars(select(Word).where(Word.source_id == source.id))
    }
    incoming_slugs = {w.slug for w in catalog.words}

    created = updated = reactivated = 0

    for norm in catalog.words:
        word = existing_words.get(norm.slug)
        if word is None:
            word = Word(
                source_id=source.id,
                import_id=import_row.id,
                slug=norm.slug,
                word=norm.word,
                normalized=norm.normalized,
                group_number=norm.group_number,
                pronunciation_url=norm.pronunciation_url,
                is_active=True,
            )
            session.add(word)
            session.flush()
            _rebuild_children(session, word, norm, catalog, import_row.id)
            created += 1
            continue

        was_inactive = not word.is_active
        content_changed = _word_needs_update(word, norm)
        # Always keep provenance/import linkage fresh.
        word.import_id = import_row.id
        word.word = norm.word
        word.normalized = norm.normalized
        word.group_number = norm.group_number
        word.pronunciation_url = norm.pronunciation_url
        word.is_active = True
        if content_changed:
            _rebuild_children(session, word, norm, catalog, import_row.id)
            updated += 1
        if was_inactive:
            reactivated += 1

    # Inactivate words no longer present upstream (never delete: learner state).
    deactivated = 0
    for slug, word in existing_words.items():
        if slug not in incoming_slugs and word.is_active:
            word.is_active = False
            deactivated += 1

    session.flush()
    return ImportResult(
        source_id=source.id,
        import_id=import_row.id,
        created_words=created,
        updated_words=updated,
        reactivated_words=reactivated,
        deactivated_words=deactivated,
        unchanged=already_imported and created == 0 and updated == 0 and deactivated == 0,
    )


def _word_needs_update(word: Word, norm: NormalizedWord) -> bool:
    """Whether a stored word's catalog content differs from the normalized one."""
    if (
        word.word != norm.word
        or word.normalized != norm.normalized
        or word.group_number != norm.group_number
        or word.pronunciation_url != norm.pronunciation_url
    ):
        return True
    stored_defs = sorted((d.position, d.content_hash) for d in word.definitions)
    incoming_defs = sorted((d.position, d.content_hash) for d in norm.definitions)
    return stored_defs != incoming_defs


def import_from_adapter(session: Session, adapter: CatalogSourceAdapter) -> ImportResult:
    """Full pipeline: fetch+validate (adapter) -> normalize -> populate.

    Runs inside the caller's transaction. If any stage raises (e.g. validation
    failure), the caller rolls back and nothing is persisted.
    """
    document = adapter.fetch()  # fetch + validate
    catalog = normalize_catalog(document)  # normalize
    return populate(session, catalog)  # populate
