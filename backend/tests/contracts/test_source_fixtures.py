"""Contract tests for the deterministic vocabulary fixtures.

These prove that the committed fixtures match the source contract
(``SourceDocument``) and that the malformed / duplicate variants fail the
contract in the ways importer failure-path tests will rely on.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.catalog.source_schema import SourceDocument
from pydantic import ValidationError

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_fixtures_directory_exists() -> None:
    assert FIXTURES.is_dir(), f"fixtures dir missing at {FIXTURES}"


def test_valid_fixture_matches_contract() -> None:
    doc = SourceDocument.model_validate(_load("vocabulary.json"))

    # Spans two groups.
    groups = {w.group for w in doc.words}
    assert groups == {1, 2}

    # Every entry carries at least one definition; provenance is complete.
    assert all(w.definitions for w in doc.words)
    assert doc.provenance.license == "CC0-1.0"
    assert doc.provenance.normalizer_version

    # Definitions carry examples and synonyms somewhere.
    assert any(d.example for w in doc.words for d in w.definitions)
    assert any(d.synonyms for w in doc.words for d in w.definitions)

    # Pronunciation is present for some entries and optional for others.
    assert any(w.pronunciation_url for w in doc.words)
    assert any(w.pronunciation_url is None for w in doc.words)


def test_valid_fixture_models_cross_group_duplicate_word() -> None:
    doc = SourceDocument.model_validate(_load("vocabulary.json"))

    # The same normalized word appears in two groups under distinct slugs,
    # mirroring the documented Vocab Mountain duplicate (e.g. "cumbersome").
    abate = [w for w in doc.words if w.word.lower() == "abate"]
    assert len(abate) == 2
    assert {w.group for w in abate} == {1, 2}
    assert {w.slug for w in abate} == {"abate", "abate-2"}

    # Distinct normalized words is one fewer than record count.
    assert len(doc.words) == 8
    assert doc.normalized_word_count() == 7


def test_duplicate_slug_fixture_is_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        SourceDocument.model_validate(_load("vocabulary.duplicate.json"))
    assert "Duplicate slugs" in str(exc.value)


def test_malformed_fixture_is_rejected_with_multiple_errors() -> None:
    with pytest.raises(ValidationError) as exc:
        SourceDocument.model_validate(_load("vocabulary.malformed.json"))

    messages = str(exc.value)
    # Blank word, empty definitions, bad group, bad pronunciation url, bad POS.
    assert exc.value.error_count() >= 3
    assert "part of speech" in messages or "definitions" in messages


def test_no_committed_third_party_dataset() -> None:
    """Guard: fixtures stay small and declare a non-proprietary license."""
    for name in ("vocabulary.json", "vocabulary.duplicate.json", "vocabulary.malformed.json"):
        raw = (FIXTURES / name).read_text()
        # Deterministic fixtures must remain tiny; a full catalog is ~1000 words.
        assert len(json.loads(raw)["words"]) <= 30
    valid = _load("vocabulary.json")
    assert valid["provenance"]["source"] == "GRE Prep Deterministic Fixture"
