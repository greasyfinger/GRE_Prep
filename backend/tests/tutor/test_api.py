"""Tutor API route + core-flow-when-tutor-down (P4-005)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.api.deps import get_tutor_service
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.enrichment.pipeline import EnrichmentSources, enrich_all
from app.tutor.service import TutorService
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.tutor.conftest import FakeModel, final

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
CATALOG = FIXTURES / "vocabulary.json"
WIKTIONARY = FIXTURES / "wiktionary.jsonl"
OEWN = FIXTURES / "oewn.json"


@pytest.fixture
def seeded_api(app: FastAPI, db: Session) -> Session:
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


def test_core_study_api_works_when_tutor_is_down(client: TestClient, seeded_api: Session) -> None:
    # No tutor configured (default): the tutor endpoint returns a graceful
    # fallback and the core endpoints are unaffected.
    assert client.get("/api/v1/catalog/piles").status_code == 200
    assert client.get("/api/v1/study/queue").status_code == 200

    tutor = client.post("/api/v1/tutor/abate", json={"action": "explain"})
    assert tutor.status_code == 200  # graceful, not an error
    body = tutor.json()
    assert body["available"] is False
    assert body["response"] is None
    assert body["error"]


def test_tutor_endpoint_returns_generated_answer_with_fake_model(
    app: FastAPI, client: TestClient, seeded_api: Session
) -> None:
    # Inject a fake model via the dependency so no network/real model is used.
    model = FakeModel([final('{"explanation": "to become less intense"}')])

    def _fake_service() -> TutorService:
        return TutorService(
            seeded_api,
            model=model,
            model_name="fake",
            model_revision="rev-1",
            quantization="q4",
            cache={},
        )

    app.dependency_overrides[get_tutor_service] = _fake_service
    try:
        resp = client.post("/api/v1/tutor/abate", json={"action": "explain"})
    finally:
        app.dependency_overrides.pop(get_tutor_service, None)

    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is True
    assert body["response"]["content_type"] == "generated"
    assert "less intense" in body["response"]["explanation"]


def test_tutor_unknown_word_is_404(client: TestClient, seeded_api: Session) -> None:
    resp = client.post("/api/v1/tutor/nonexistent", json={"action": "explain"})
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_tutor_invalid_action_is_422(client: TestClient, seeded_api: Session) -> None:
    resp = client.post("/api/v1/tutor/abate", json={"action": "hack"})
    assert resp.status_code == 422


def test_word_id_resolution_matches_catalog(seeded_api: Session) -> None:
    # Sanity: slug resolves to a real word id (route uses this).
    word = seeded_api.scalars(select(Word).where(Word.slug == "abate")).one()
    assert word.id > 0
