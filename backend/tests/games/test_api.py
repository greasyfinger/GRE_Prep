"""API tests for /api/v1/study/games/* endpoints.

Tests cover:
  - 200 + correct JSON shape for each endpoint
  - Bad ``type`` => 422 problem response
  - ``groups`` query param parsing (comma-separated ints)
  - not_enough path
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.catalog.models import Word
from app.learning.clock import FixedClock
from app.learning.models import Rating, SchedulerState  # noqa: F401
from app.learning.scheduler import FsrsSchedulerAdapter
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"

T0 = dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.UTC)
CLOCK = FixedClock(T0)


def _introduce_word(db: Session, word: Word) -> None:
    adapter = FsrsSchedulerAdapter(clock=CLOCK)
    state = adapter.introduce(word_id=word.id, rating=Rating.good, reviewed_at=T0)
    db.add(state)
    db.commit()


@pytest.fixture
def seeded(app: FastAPI, db: Session) -> Iterator[Session]:
    """Import catalog and introduce all 8 words so they are in the learned pile."""
    import_from_adapter(db, FileCatalogAdapter(VALID))
    db.commit()
    words = {w.slug: w for w in db.scalars(select(Word))}
    slugs = [
        "abate", "cogent", "candor", "prudent",
        "gregarious", "laconic", "quell", "abate-2",
    ]
    for slug in slugs:
        _introduce_word(db, words[slug])
    yield db


# ---------------------------------------------------------------------------
# /study/games/options
# ---------------------------------------------------------------------------


class TestOptionsEndpoint:
    def test_200_shape(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/options?type=definition")
        assert resp.status_code == 200
        body = resp.json()
        assert "groups" in body
        assert "total_eligible" in body
        assert isinstance(body["groups"], list)
        assert isinstance(body["total_eligible"], int)

    def test_group_fields_present(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/options?type=definition")
        assert resp.status_code == 200
        body = resp.json()
        for g in body["groups"]:
            assert "group_number" in g
            assert "definition_count" in g
            assert "synonym_count" in g
            assert "eligible_count" in g

    def test_only_learned_groups_appear(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/options?type=definition")
        assert resp.status_code == 200
        body = resp.json()
        group_nums = {g["group_number"] for g in body["groups"]}
        # Fixture has groups 1 and 2; all words introduced
        assert group_nums == {1, 2}

    def test_no_words_returns_empty(
        self, client: TestClient, db: Session, app: FastAPI
    ) -> None:
        """With catalog but no introduced words, options returns empty."""
        import_from_adapter(db, FileCatalogAdapter(VALID))
        db.commit()
        resp = client.get("/api/v1/study/games/options?type=definition")
        assert resp.status_code == 200
        body = resp.json()
        assert body["groups"] == []
        assert body["total_eligible"] == 0

    def test_bad_type_returns_422(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/options?type=invalid_type")
        assert resp.status_code == 422

    def test_synonym_type(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/options?type=synonym")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total_eligible"] > 0

    def test_both_type(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/options?type=both")
        assert resp.status_code == 200
        body = resp.json()
        assert body["total_eligible"] > 0


# ---------------------------------------------------------------------------
# /study/games/quiz
# ---------------------------------------------------------------------------


class TestQuizEndpoint:
    def test_200_shape(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/quiz?type=definition&seed=42")
        assert resp.status_code == 200
        body = resp.json()
        assert "questions" in body
        assert "not_enough" in body
        assert "needed" in body
        assert "available" in body

    def test_question_fields_present(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/quiz?type=definition&seed=42")
        assert resp.status_code == 200
        body = resp.json()
        assert body["not_enough"] is False
        for q in body["questions"]:
            assert "word" in q
            assert "slug" in q
            assert "kind" in q
            assert "prompt" in q
            assert "options" in q
            assert "answer_index" in q
            assert "group_number" in q
            assert len(q["options"]) == 4
            assert 0 <= q["answer_index"] < 4

    def test_determinism_via_seed(self, client: TestClient, seeded: Session) -> None:
        r1 = client.get("/api/v1/study/games/quiz?type=definition&seed=999&count=5")
        r2 = client.get("/api/v1/study/games/quiz?type=definition&seed=999&count=5")
        assert r1.json()["questions"] == r2.json()["questions"]

    def test_groups_filter(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/quiz?type=definition&groups=1&seed=1")
        assert resp.status_code == 200
        body = resp.json()
        for q in body["questions"]:
            assert q["group_number"] == 1

    def test_groups_multiple(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/quiz?type=definition&groups=1,2&seed=2")
        assert resp.status_code == 200
        assert resp.json()["not_enough"] is False

    def test_bad_type_returns_422(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/quiz?type=nonsense&seed=1")
        assert resp.status_code == 422

    def test_bad_groups_returns_422(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/quiz?type=definition&groups=abc&seed=1")
        assert resp.status_code == 422

    def test_not_enough_with_few_words(
        self, client: TestClient, db: Session, app: FastAPI
    ) -> None:
        """With fewer than 4 learned words, not_enough=True."""
        import_from_adapter(db, FileCatalogAdapter(VALID))
        db.commit()
        words = {w.slug: w for w in db.scalars(select(Word))}
        # Introduce only 3
        for slug in ["abate", "cogent", "candor"]:
            _introduce_word(db, words[slug])

        resp = client.get("/api/v1/study/games/quiz?type=definition&seed=42")
        assert resp.status_code == 200
        body = resp.json()
        assert body["not_enough"] is True
        assert body["questions"] == []

    def test_count_param(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/quiz?type=definition&count=3&seed=5")
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["questions"]) <= 3


# ---------------------------------------------------------------------------
# /study/games/matching
# ---------------------------------------------------------------------------


class TestMatchingEndpoint:
    def test_200_shape(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/matching?type=definition&seed=42")
        assert resp.status_code == 200
        body = resp.json()
        assert "pairs" in body
        assert "not_enough" in body
        assert "needed" in body
        assert "available" in body

    def test_pair_fields_present(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/matching?type=definition&seed=42")
        assert resp.status_code == 200
        body = resp.json()
        assert body["not_enough"] is False
        for p in body["pairs"]:
            assert "word" in p
            assert "slug" in p
            assert "kind" in p
            assert "match_text" in p
            assert "group_number" in p

    def test_default_size(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/matching?type=definition&seed=42")
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["pairs"]) == 5  # default size

    def test_custom_size(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/matching?type=definition&size=3&seed=42")
        assert resp.status_code == 200
        assert len(resp.json()["pairs"]) == 3

    def test_determinism_via_seed(self, client: TestClient, seeded: Session) -> None:
        r1 = client.get("/api/v1/study/games/matching?type=definition&seed=888&size=4")
        r2 = client.get("/api/v1/study/games/matching?type=definition&seed=888&size=4")
        assert r1.json()["pairs"] == r2.json()["pairs"]

    def test_groups_filter(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/matching?type=definition&groups=2&seed=3")
        assert resp.status_code == 200
        body = resp.json()
        for p in body["pairs"]:
            assert p["group_number"] == 2

    def test_bad_type_returns_422(self, client: TestClient, seeded: Session) -> None:
        resp = client.get("/api/v1/study/games/matching?type=bad&seed=1")
        assert resp.status_code == 422

    def test_not_enough_with_one_word(
        self, client: TestClient, db: Session, app: FastAPI
    ) -> None:
        import_from_adapter(db, FileCatalogAdapter(VALID))
        db.commit()
        words = {w.slug: w for w in db.scalars(select(Word))}
        _introduce_word(db, words["abate"])

        resp = client.get("/api/v1/study/games/matching?type=definition&seed=42")
        assert resp.status_code == 200
        body = resp.json()
        assert body["not_enough"] is True
        assert body["pairs"] == []
