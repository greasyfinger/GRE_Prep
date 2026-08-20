"""Importer tests: determinism, idempotency, failure isolation, inactivation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import CatalogImport, Definition, Source, Word
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"
MALFORMED = FIXTURES / "vocabulary.malformed.json"
DUPLICATE = FIXTURES / "vocabulary.duplicate.json"


def _import(db: Session, path: Path) -> object:
    result = import_from_adapter(db, FileCatalogAdapter(path))
    db.commit()
    return result


def test_fixture_imports_deterministically(db: Session) -> None:
    result = _import(db, VALID)
    assert result.created_words == 8  # 8 records in the valid fixture
    assert result.deactivated_words == 0

    words = db.scalars(select(Word)).all()
    assert len(words) == 8
    # Cross-group duplicate is represented as two rows.
    abate = db.scalars(select(Word).where(Word.normalized == "abate")).all()
    assert {w.group_number for w in abate} == {1, 2}
    # Definitions and provenance are populated.
    definitions = db.scalars(select(Definition)).all()
    assert len(definitions) == 8
    assert all(d.source_name == "GRE Prep Deterministic Fixture" for d in definitions)
    assert all(d.license == "CC0-1.0" for d in definitions)


def test_content_hash_is_stable_across_runs(db: Session) -> None:
    from app.catalog.normalize import normalize_catalog

    doc = FileCatalogAdapter(VALID).fetch()
    h1 = normalize_catalog(doc).content_hash
    h2 = normalize_catalog(FileCatalogAdapter(VALID).fetch()).content_hash
    assert h1 == h2 and h1


def test_reimport_is_idempotent(db: Session) -> None:
    first = _import(db, VALID)
    word_ids_before = sorted(w.id for w in db.scalars(select(Word)))
    def_count_before = db.scalar(select(func.count()).select_from(Definition))

    second = _import(db, VALID)

    # No new words/definitions; identity preserved; single import row.
    word_ids_after = sorted(w.id for w in db.scalars(select(Word)))
    def_count_after = db.scalar(select(func.count()).select_from(Definition))
    assert word_ids_before == word_ids_after
    assert def_count_before == def_count_after
    assert second.created_words == 0
    assert second.updated_words == 0
    assert second.unchanged is True
    imports = db.scalars(select(CatalogImport)).all()
    assert len(imports) == 1
    assert first.import_id == second.import_id


def test_malformed_input_fails_without_partial_population(db: Session) -> None:
    with pytest.raises(ValidationError):
        import_from_adapter(db, FileCatalogAdapter(MALFORMED))
    db.rollback()

    # Nothing was written.
    assert db.scalar(select(func.count()).select_from(Word)) == 0
    assert db.scalar(select(func.count()).select_from(Source)) == 0
    assert db.scalar(select(func.count()).select_from(Definition)) == 0


def test_duplicate_slug_input_fails_without_partial_population(db: Session) -> None:
    with pytest.raises(ValidationError):
        import_from_adapter(db, FileCatalogAdapter(DUPLICATE))
    db.rollback()
    assert db.scalar(select(func.count()).select_from(Word)) == 0


def test_removed_upstream_entries_become_inactive_not_deleted(db: Session, tmp_path: Path) -> None:
    _import(db, VALID)
    total_before = db.scalar(select(func.count()).select_from(Word))

    # Build a reduced snapshot dropping the group-2 words.
    doc = json.loads(VALID.read_text())
    doc["words"] = [w for w in doc["words"] if w["group"] == 1]
    doc["provenance"]["source_version"] = "fixture-2026.01-reduced"
    reduced = tmp_path / "reduced.json"
    reduced.write_text(json.dumps(doc))

    result = _import(db, reduced)

    # No rows deleted; the dropped words are inactive.
    total_after = db.scalar(select(func.count()).select_from(Word))
    assert total_after == total_before
    assert result.deactivated_words == 4  # four group-2 words dropped
    inactive = db.scalars(select(Word).where(Word.is_active == False)).all()  # noqa: E712
    assert {w.group_number for w in inactive} == {2}
    active = db.scalars(select(Word).where(Word.is_active == True)).all()  # noqa: E712
    assert {w.group_number for w in active} == {1}


def test_reactivation_when_entry_returns(db: Session, tmp_path: Path) -> None:
    _import(db, VALID)
    doc = json.loads(VALID.read_text())
    reduced_doc = {**doc, "words": [w for w in doc["words"] if w["group"] == 1]}
    reduced_doc["provenance"] = {**doc["provenance"], "source_version": "reduced"}
    reduced = tmp_path / "reduced.json"
    reduced.write_text(json.dumps(reduced_doc))
    _import(db, reduced)

    # Re-import the full fixture: previously-deactivated words reactivate.
    result = _import(db, VALID)
    assert result.reactivated_words == 4
    assert db.scalar(select(func.count()).select_from(Word).where(Word.is_active == False)) == 0  # noqa: E712
