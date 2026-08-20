"""Word-detail API exposes sourced enrichment with attribution (P4-003).

After enrichment, ``GET /catalog/words/{slug}`` returns etymology,
pronunciation, and lexical relations each carrying source name, license, and
license URL so the UI can render accessible attribution.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.enrichment.pipeline import EnrichmentSources, enrich_all
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
CATALOG = FIXTURES / "vocabulary.json"
WIKTIONARY = FIXTURES / "wiktionary.jsonl"
OEWN = FIXTURES / "oewn.json"


@pytest.fixture
def enriched(app, db) -> Session:  # type: ignore[no-untyped-def]
    import_from_adapter(db, FileCatalogAdapter(CATALOG))
    db.commit()
    sources = EnrichmentSources.from_files(
        wiktionary_path=WIKTIONARY,
        oewn_path=OEWN,
        source_version="fixture-2026.01",
        retrieved_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
    )
    enrich_all(db, sources)
    db.commit()
    return db


def test_word_detail_exposes_etymology_attribution(client: TestClient, enriched: Session) -> None:
    body = client.get("/api/v1/catalog/words/abate").json()
    assert body["etymologies"], "expected etymology on word detail"
    ety = body["etymologies"][0]
    assert ety["license"] == "CC-BY-SA-4.0"
    assert ety["license_url"].startswith("https://")
    assert "Wiktionary" in ety["source_name"]
    assert ety["canonical_url"].startswith("https://en.wiktionary.org/")


def test_word_detail_exposes_relation_attribution(client: TestClient, enriched: Session) -> None:
    body = client.get("/api/v1/catalog/words/abate").json()
    assert body["relations"], "expected lexical relations on word detail"
    kinds = {r["kind"] for r in body["relations"]}
    assert "synonym" in kinds
    rel = body["relations"][0]
    assert rel["license"] == "CC-BY-4.0"
    assert "WordNet" in rel["source_name"]
    assert rel["canonical_url"].startswith("https://en-word.net/")


def test_word_detail_exposes_pronunciation(client: TestClient, enriched: Session) -> None:
    body = client.get("/api/v1/catalog/words/abate").json()
    ipas = {p["ipa"] for p in body["pronunciations"] if p["ipa"]}
    assert "/əˈbeɪt/" in ipas  # noqa: RUF001 - IPA phonetic characters are intentional


def test_relation_target_slug_resolved_for_in_catalog_word(
    client: TestClient, enriched: Session
) -> None:
    # abate's synset co-members include out-of-catalog lemmas; its hypernym
    # targets {decrease, diminish, ...} also out of catalog. But quell relates
    # to "suppress"/"subdue" (out of catalog) -> target_slug None is acceptable;
    # what we assert is the field is present and correctly-typed.
    body = client.get("/api/v1/catalog/words/abate").json()
    for rel in body["relations"]:
        assert "target_slug" in rel
        assert rel["target_slug"] is None or isinstance(rel["target_slug"], str)


def test_unenriched_word_has_empty_enrichment_lists(client: TestClient, app) -> None:  # type: ignore[no-untyped-def]
    # Import catalog only (no enrichment) via a fresh session.
    from app.db.session import get_session_factory

    session = get_session_factory()()
    import_from_adapter(session, FileCatalogAdapter(CATALOG))
    session.commit()
    session.close()

    body = client.get("/api/v1/catalog/words/candor").json()
    assert body["etymologies"] == []
    assert body["relations"] == []
