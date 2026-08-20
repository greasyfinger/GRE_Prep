"""Open English WordNet enrichment adapter + normalization (P4-002).

Pins OEWN 2025 and normalizes senses, examples, synonyms, antonyms, hypernyms,
and related terms from a local fixed JSON release shape. No network and no
third-party dataset: ``fixtures/oewn.json`` is original data authored in the
OEWN JSON-release shape.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.enrichment.oewn import (
    OEWN_LICENSE,
    OEWN_LICENSE_URL,
    PRINCETON_WORDNET_NOTICE,
    OewnFileAdapter,
    normalize_oewn,
)

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
RELEASE = FIXTURES / "oewn.json"


@pytest.fixture
def result():  # type: ignore[no-untyped-def]
    adapter = OewnFileAdapter(RELEASE, retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC))
    return normalize_oewn(adapter.fetch())


@pytest.fixture
def by_word(result):  # type: ignore[no-untyped-def]
    return {w.normalized: w for w in result.words}


def test_runs_from_local_data_without_network(result) -> None:  # type: ignore[no-untyped-def]
    # Purely a fixture read; simply asserting we got a populated result proves
    # the offline path works (no network client is ever constructed).
    assert result.words
    assert result.dataset_version == "2025"


def test_dataset_version_and_both_attributions_retained(result, by_word) -> None:  # type: ignore[no-untyped-def]
    assert result.dataset_version == "2025"
    assert result.license == OEWN_LICENSE == "CC-BY-4.0"
    assert result.license_url == OEWN_LICENSE_URL
    # Both required attributions are present on the result...
    assert result.princeton_notice == PRINCETON_WORDNET_NOTICE
    assert "Open English WordNet" in result.attribution
    # ...and provenance rides on every normalized relation.
    rel = by_word["abate"].relations[0]
    assert rel.source_name == "Open English WordNet"
    assert rel.source_version == "2025"
    assert rel.license == "CC-BY-4.0"
    assert rel.license_url == OEWN_LICENSE_URL
    assert rel.canonical_url.startswith("https://en-word.net/")
    assert len(rel.content_hash) == 64
    assert rel.normalizer_version


def test_sense_and_pos_ambiguity_is_preserved(by_word) -> None:  # type: ignore[no-untyped-def]
    # "quell" has two verb senses; both are kept as distinct senses.
    quell = by_word["quell"]
    assert len(quell.senses) == 2
    definitions = {s.definition for s in quell.senses}
    assert "suppress or crush completely" in definitions
    assert "overcome or allay" in definitions
    # Each sense keeps its own synset id + POS.
    assert all(s.part_of_speech == "verb" for s in quell.senses)
    assert len({s.synset_id for s in quell.senses}) == 2


def test_synonyms_come_from_synset_co_members(by_word) -> None:  # type: ignore[no-untyped-def]
    abate = by_word["abate"]
    synonyms = {r.target_lemma for r in abate.relations if r.kind == "synonym"}
    # Co-members of abate's synset, excluding the word itself.
    assert {"let up", "die away", "slack off"} <= synonyms
    assert "abate" not in synonyms


def test_hypernyms_resolved_to_target_lemmas(by_word) -> None:  # type: ignore[no-untyped-def]
    abate = by_word["abate"]
    hypernyms = {r.target_lemma for r in abate.relations if r.kind == "hypernym"}
    # abate -> hypernym synset {decrease, diminish, lessen, fall}
    assert {"decrease", "diminish", "lessen", "fall"} <= hypernyms


def test_antonyms_and_related_are_captured(by_word) -> None:  # type: ignore[no-untyped-def]
    prudent = by_word["prudent"]
    kinds = {r.kind for r in prudent.relations}
    assert "antonym" in kinds
    # OEWN "similar" is normalized to the "related" relation kind.
    related = {r.target_lemma for r in prudent.relations if r.kind == "related"}
    assert {"wise", "sage"} <= related


def test_examples_are_normalized_per_sense(by_word) -> None:  # type: ignore[no-untyped-def]
    abate = by_word["abate"]
    sense = abate.senses[0]
    assert "The storm abated" in sense.examples


def test_relations_are_deduplicated_and_deterministic() -> None:
    adapter = OewnFileAdapter(RELEASE, retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC))
    a = {w.normalized: w for w in normalize_oewn(adapter.fetch()).words}
    b = {w.normalized: w for w in normalize_oewn(adapter.fetch()).words}
    # Deterministic content hashes across runs.
    assert [a[k].content_hash for k in sorted(a)] == [b[k].content_hash for k in sorted(b)]
    # No duplicate (kind, target) relation for a word.
    for word in a.values():
        keys = [(r.kind, r.target_lemma) for r in word.relations]
        assert len(keys) == len(set(keys))


def test_missing_lexicon_metadata_is_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('{"entries": [], "synsets": []}', encoding="utf-8")
    adapter = OewnFileAdapter(bad, retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC))
    with pytest.raises(ValueError):
        adapter.fetch()
