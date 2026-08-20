"""Catalog schema tests: provenance retention, duplicate words, and the
guarantee that deleting an import cannot cascade into (learner) rows.
"""

from __future__ import annotations

import datetime as dt

from app.catalog.models import (
    CatalogImport,
    Definition,
    Example,
    LexicalRelation,
    Source,
    Word,
)
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

UTC = dt.UTC


def _source(db: Session) -> Source:
    src = Source(
        name="Fixture Catalog",
        kind="catalog",
        license="CC0-1.0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        homepage_url="https://example.invalid/catalog",
    )
    db.add(src)
    db.flush()
    return src


def _import(
    db: Session, source: Source, version: str = "v1", content_hash: str = "hash-1"
) -> CatalogImport:
    imp = CatalogImport(
        source_id=source.id,
        source_version=version,
        content_hash=content_hash,
        normalizer_version="norm-1",
        retrieved_at=dt.datetime(2026, 1, 1, tzinfo=UTC),
        word_count=0,
    )
    db.add(imp)
    db.flush()
    return imp


def _provenance() -> dict[str, object]:
    return {
        "source_name": "Fixture Catalog",
        "source_version": "v1",
        "canonical_url": "https://example.invalid/catalog",
        "license": "CC0-1.0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "retrieved_at": dt.datetime(2026, 1, 1, tzinfo=UTC),
        "content_hash": "abc123",
        "normalizer_version": "norm-1",
    }


def test_factual_records_retain_full_provenance(db: Session) -> None:
    src = _source(db)
    imp = _import(db, src)
    word = Word(
        source_id=src.id,
        import_id=imp.id,
        slug="abate",
        word="abate",
        normalized="abate",
        group_number=1,
    )
    db.add(word)
    db.flush()
    definition = Definition(
        word_id=word.id,
        import_id=imp.id,
        position=0,
        part_of_speech="verb",
        definition="to lessen",
        synonyms='["subside"]',
        **_provenance(),
    )
    db.add(definition)
    db.commit()

    loaded = db.get(Definition, definition.id)
    assert loaded is not None
    for field in (
        "source_name",
        "source_version",
        "canonical_url",
        "license",
        "license_url",
        "retrieved_at",
        "content_hash",
        "normalizer_version",
    ):
        assert getattr(loaded, field), f"missing provenance field {field}"


def test_duplicate_normalized_word_across_groups(db: Session) -> None:
    src = _source(db)
    imp = _import(db, src)
    db.add_all(
        [
            Word(
                source_id=src.id,
                import_id=imp.id,
                slug="abate",
                word="abate",
                normalized="abate",
                group_number=1,
            ),
            Word(
                source_id=src.id,
                import_id=imp.id,
                slug="abate-2",
                word="abate",
                normalized="abate",
                group_number=2,
            ),
        ]
    )
    db.commit()

    rows = db.scalars(select(Word).where(Word.normalized == "abate")).all()
    assert len(rows) == 2
    assert {w.group_number for w in rows} == {1, 2}
    assert {w.slug for w in rows} == {"abate", "abate-2"}


def test_deleting_import_does_not_delete_words_or_children(db: Session) -> None:
    src = _source(db)
    imp = _import(db, src)
    word = Word(
        source_id=src.id,
        import_id=imp.id,
        slug="cogent",
        word="cogent",
        normalized="cogent",
        group_number=1,
    )
    db.add(word)
    db.flush()
    db.add(
        Definition(
            word_id=word.id,
            import_id=imp.id,
            position=0,
            part_of_speech="adjective",
            definition="convincing",
            **_provenance(),
        )
    )
    db.commit()
    word_id = word.id

    # Delete the import snapshot.
    db.delete(db.get(CatalogImport, imp.id))
    db.commit()
    db.expire_all()

    surviving = db.get(Word, word_id)
    assert surviving is not None, "word must survive import deletion"
    assert surviving.import_id is None, "import link should be nulled, not cascade-deleted"
    assert len(surviving.definitions) == 1
    assert surviving.definitions[0].import_id is None


def test_relation_and_example_links_survive_import_deletion(db: Session) -> None:
    src = _source(db)
    imp = _import(db, src)
    word = Word(
        source_id=src.id,
        import_id=imp.id,
        slug="quell",
        word="quell",
        normalized="quell",
        group_number=2,
    )
    db.add(word)
    db.flush()
    db.add_all(
        [
            Example(
                word_id=word.id, import_id=imp.id, text="They quelled the unrest.", **_provenance()
            ),
            LexicalRelation(
                word_id=word.id,
                import_id=imp.id,
                kind="synonym",
                target_lemma="suppress",
                **_provenance(),
            ),
        ]
    )
    db.commit()

    db.delete(db.get(CatalogImport, imp.id))
    db.commit()
    db.expire_all()

    example = db.scalars(select(Example).where(Example.word_id == word.id)).one()
    relation = db.scalars(select(LexicalRelation).where(LexicalRelation.word_id == word.id)).one()
    assert example.import_id is None
    assert relation.import_id is None


def test_all_expected_tables_present(engine) -> None:  # type: ignore[no-untyped-def]
    names = set(inspect(engine).get_table_names())
    assert {
        "sources",
        "catalog_imports",
        "words",
        "definitions",
        "examples",
        "etymologies",
        "lexical_relations",
    } <= names
