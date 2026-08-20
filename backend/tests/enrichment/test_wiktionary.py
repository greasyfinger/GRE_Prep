"""Wiktionary/Kaikki enrichment adapter + normalization (P4-001).

These tests pin the contract: a Kaikki/Wiktextract-style JSONL snapshot is
parsed (acquisition), filtered to English, and normalized into deterministic
etymology + pronunciation records carrying full CC BY-SA provenance. No network
and no third-party dataset are involved: the fixture is original, hand-authored
data in the Kaikki shape (``fixtures/wiktionary.jsonl``).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.enrichment.wiktionary import (
    WIKTIONARY_LICENSE,
    WIKTIONARY_LICENSE_URL,
    KaikkiFileAdapter,
    normalize_wiktionary_entries,
)

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
SNAPSHOT = FIXTURES / "wiktionary.jsonl"


@pytest.fixture
def normalized():  # type: ignore[no-untyped-def]
    adapter = KaikkiFileAdapter(
        SNAPSHOT,
        source_version="kaikki-fixture-2026.01",
        retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
    )
    entries = adapter.fetch()
    return {e.normalized: e for e in normalize_wiktionary_entries(entries)}


def test_only_english_entries_are_kept(normalized) -> None:  # type: ignore[no-untyped-def]
    # The Italian "abate" row must not leak into the English enrichment.
    abate = normalized["abate"]
    assert all(e.language == "English" for e in [abate])
    # Its etymologies are the two English ones, not the Italian one.
    texts = [e.text for e in abate.etymologies]
    assert not any("ecclesiastico" in t for t in texts)


def test_multiple_etymology_and_pos_records_are_handled(normalized) -> None:  # type: ignore[no-untyped-def]
    abate = normalized["abate"]
    # Two distinct English etymologies (verb + legal noun sense).
    assert len(abate.etymologies) == 2
    pos = {e.part_of_speech for e in abate.etymologies}
    assert pos == {"verb", "noun"}
    assert any("Latin battuere" in e.text for e in abate.etymologies)
    assert any("Anglo-Norman" in e.text for e in abate.etymologies)


def test_missing_etymology_is_explicit(normalized) -> None:  # type: ignore[no-untyped-def]
    # "candor" has pronunciation but no etymology_text upstream.
    candor = normalized["candor"]
    assert candor.etymologies == ()
    assert candor.has_etymology is False
    # A pronunciation is still captured.
    assert candor.pronunciations


def test_lemma_fallback_is_source_supported_only(normalized) -> None:  # type: ignore[no-untyped-def]
    # "abated" is upstream-declared form_of "abate": its lemma is source-backed.
    abated = normalized["abated"]
    assert abated.lemma == "abate"
    # A word with no upstream form_of declaration has no fabricated lemma.
    assert normalized["cogent"].lemma is None


def test_ipa_and_audio_metadata_normalized(normalized) -> None:  # type: ignore[no-untyped-def]
    abate = normalized["abate"]
    ipas = {p.ipa for p in abate.pronunciations if p.ipa}
    assert "/əˈbeɪt/" in ipas
    audio = [p for p in abate.pronunciations if p.audio_url]
    assert audio and audio[0].audio_url.startswith("https://")


def test_provenance_is_cc_by_sa_and_complete(normalized) -> None:  # type: ignore[no-untyped-def]
    ety = normalized["abate"].etymologies[0]
    assert ety.license == WIKTIONARY_LICENSE == "CC-BY-SA-4.0"
    assert ety.license_url == WIKTIONARY_LICENSE_URL
    assert ety.canonical_url == "https://en.wiktionary.org/wiki/abate"
    assert ety.source_name == "English Wiktionary (Kaikki)"
    assert ety.source_version == "kaikki-fixture-2026.01"
    assert ety.retrieved_at == dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    # Revision/page id retained when available; content hash + extractor set.
    assert ety.source_revision == "1002" or ety.source_revision  # page id present
    assert len(ety.content_hash) == 64
    assert ety.normalizer_version


def test_normalization_is_deterministic() -> None:
    adapter = KaikkiFileAdapter(
        SNAPSHOT,
        source_version="kaikki-fixture-2026.01",
        retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
    )
    a = {e.normalized: e for e in normalize_wiktionary_entries(adapter.fetch())}
    b = {e.normalized: e for e in normalize_wiktionary_entries(adapter.fetch())}
    assert [a[k].content_hash for k in sorted(a)] == [b[k].content_hash for k in sorted(b)]
    # Etymology hashes are stable across runs too.
    assert a["abate"].etymologies[0].content_hash == b["abate"].etymologies[0].content_hash


def test_malformed_jsonl_line_is_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"word": "ok", "lang": "English"}\n{not json}\n', encoding="utf-8")
    adapter = KaikkiFileAdapter(
        bad, source_version="v", retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    )
    with pytest.raises(ValueError, match="line 2"):
        adapter.fetch()
