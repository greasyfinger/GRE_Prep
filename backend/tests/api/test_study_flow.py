"""End-to-end API workflow: import -> piles -> learn -> review -> idempotency.

Uses the frozen clock injected by the app fixture, which the test advances to
make a scheduled card due.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.learning.clock import FixedClock
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"


@pytest.fixture
def seeded(app, db) -> Session:  # type: ignore[no-untyped-def]
    """Import the fixture catalog into the app's database."""
    import_from_adapter(db, FileCatalogAdapter(VALID))
    db.commit()
    return db


def test_word_detail_exposes_curated_facts_with_provenance(
    client: TestClient, seeded: Session
) -> None:
    resp = client.get("/api/v1/catalog/words/abate")
    assert resp.status_code == 200
    body = resp.json()
    assert body["slug"] == "abate"
    assert body["definitions"]
    d = body["definitions"][0]
    assert d["part_of_speech"] == "verb"
    assert d["source_name"] == "GRE Prep Deterministic Fixture"
    assert d["license"] == "CC0-1.0"


def test_word_detail_404_uses_problem_contract(client: TestClient, seeded: Session) -> None:
    resp = client.get("/api/v1/catalog/words/nonexistent")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")
    body = resp.json()
    assert body["status"] == 404 and body["title"] == "Not found"


def test_fresh_piles_are_all_not_done(client: TestClient, seeded: Session) -> None:
    resp = client.get("/api/v1/catalog/piles")
    assert resp.status_code == 200
    counts = resp.json()
    assert counts == {"not_done": 8, "revision": 0, "done": 0, "overdue": 0, "total": 8}


def test_complete_learn_then_review_workflow(
    client: TestClient, seeded: Session, frozen_clock: FixedClock
) -> None:
    # 1. Queue offers new words.
    queue = client.get("/api/v1/study/queue").json()
    assert queue["items"], "expected new words in the queue"
    first = queue["items"][0]
    assert first["reason"] == "new"
    slug = first["slug"]
    word_id = first["word_id"]

    # 2. Create a learn session.
    session_resp = client.post("/api/v1/study/sessions", json={"kind": "learn"})
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    # 3. Reveal the answer (no scheduler state yet).
    reveal = client.get(f"/api/v1/study/reveal/{slug}").json()
    assert reveal["word"]["slug"] == slug
    assert reveal["scheduler_state"] is None

    # 4. Submit a "good" learn rating.
    submit = client.post(
        "/api/v1/study/reviews",
        json={
            "word_id": word_id,
            "rating": 3,
            "idempotency_key": "learn-1",
            "mode": "learn",
            "session_id": session_id,
        },
    )
    assert submit.status_code == 200
    result = submit.json()
    assert result["created"] is True
    assert result["event"]["is_correct"] is True
    due_after = result["scheduler_state"]["due"]
    assert due_after is not None

    # 5. The word left Not Done.
    counts = client.get("/api/v1/catalog/piles").json()
    assert counts["not_done"] == 7
    assert counts["total"] == 8

    # 6. Advance the clock past the due instant; the card becomes due.
    frozen_clock.set(dt.datetime.fromisoformat(due_after) + dt.timedelta(days=2))
    queue2 = client.get("/api/v1/study/queue").json()
    due_slugs = {
        i["slug"] for i in queue2["items"] if i["reason"] in ("overdue", "due_today", "learning")
    }
    assert slug in due_slugs

    # 7. Review it again (correct).
    review2 = client.post(
        "/api/v1/study/reviews",
        json={"word_id": word_id, "rating": 3, "idempotency_key": "review-2", "mode": "recall"},
    )
    assert review2.status_code == 200
    assert review2.json()["scheduler_state"]["reps"] == 2


def test_incorrect_review_enters_relearning(
    client: TestClient, seeded: Session, frozen_clock: FixedClock
) -> None:
    word = client.get("/api/v1/catalog/words/cogent").json()
    word_id = word["id"]

    # Learn it well enough to graduate to review, then fail it.
    client.post(
        "/api/v1/study/reviews",
        json={"word_id": word_id, "rating": 4, "idempotency_key": "k-a", "mode": "learn"},
    )
    # Fail a subsequent review.
    resp = client.post(
        "/api/v1/study/reviews",
        json={"word_id": word_id, "rating": 1, "idempotency_key": "k-b", "mode": "recall"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["event"]["is_correct"] is False
    assert body["scheduler_state"]["state"] in ("relearning", "learning")


def test_duplicate_review_submission_is_idempotent(client: TestClient, seeded: Session) -> None:
    word = client.get("/api/v1/catalog/words/quell").json()
    payload = {
        "word_id": word["id"],
        "rating": 3,
        "idempotency_key": "dup-key",
        "mode": "learn",
    }
    first = client.post("/api/v1/study/reviews", json=payload)
    assert first.status_code == 200
    assert first.json()["created"] is True
    first_event_id = first.json()["event"]["id"]
    first_reps = first.json()["scheduler_state"]["reps"]

    # Same idempotency key -> no new event, no extra schedule advance.
    second = client.post("/api/v1/study/reviews", json=payload)
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert second.json()["event"]["id"] == first_event_id
    assert second.json()["scheduler_state"]["reps"] == first_reps


def test_review_unknown_word_uses_problem_contract(client: TestClient, seeded: Session) -> None:
    resp = client.post(
        "/api/v1/study/reviews",
        json={"word_id": 999999, "rating": 3, "idempotency_key": "x", "mode": "learn"},
    )
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_review_validation_error_uses_problem_contract(client: TestClient, seeded: Session) -> None:
    # rating 9 is out of range (1-4) -> 422 problem+json.
    resp = client.post(
        "/api/v1/study/reviews",
        json={"word_id": 1, "rating": 9, "idempotency_key": "y", "mode": "learn"},
    )
    assert resp.status_code == 422
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.json()["title"] == "Request validation failed"


def test_reused_key_for_different_word_returns_conflict_not_500(
    client: TestClient, seeded: Session
) -> None:
    """Regression: reusing an idempotency key for a second word must be a
    handled 409 problem, never an HTTP 500 crash or a silent cross-word swap."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    cogent = client.get("/api/v1/catalog/words/cogent").json()

    first = client.post(
        "/api/v1/study/reviews",
        json={"word_id": abate["id"], "rating": 3, "idempotency_key": "shared", "mode": "learn"},
    )
    assert first.status_code == 200

    # Same key, different word (which has no scheduler state yet).
    conflict = client.post(
        "/api/v1/study/reviews",
        json={"word_id": cogent["id"], "rating": 3, "idempotency_key": "shared", "mode": "learn"},
    )
    assert conflict.status_code == 409
    assert conflict.headers["content-type"].startswith("application/problem+json")
    assert conflict.json()["type"] == "idempotency-key-conflict"

    # The second word still has no recorded review (nothing was swapped in).
    reveal = client.get(f"/api/v1/study/reveal/{cogent['slug']}").json()
    assert reveal["scheduler_state"] is None


def test_review_with_unknown_session_id_uses_problem_contract(
    client: TestClient, seeded: Session
) -> None:
    """Regression: a nonexistent session_id used to raise a raw FK error (500)."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/reviews",
        json={
            "word_id": abate["id"],
            "rating": 3,
            "idempotency_key": "with-bad-session",
            "mode": "learn",
            "session_id": 999999,
        },
    )
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")
    # The failed submission left no review or scheduler state behind.
    reveal = client.get(f"/api/v1/study/reveal/{abate['slug']}").json()
    assert reveal["scheduler_state"] is None
