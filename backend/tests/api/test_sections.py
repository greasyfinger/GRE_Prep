"""API tests for Workstream C: backlog move + section list/count endpoints.

Coverage:
- Counts reconcile: to_learn + learned + backlog == total (active words)
- Moving a learned word to backlog: removed from Learned, added to Backlog,
  disappears from review queue
- return_to_learned reverses the backlog move
- Moving a never-introduced word -> 409 word-not-introduced
- Section list: pagination (limit/offset) works correctly
- Section list with invalid section name -> 422
- Section list with unknown path -> FastAPI enum validation (422)
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from app.api.deps import get_judge_service
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.tutor.judge_schemas import JudgeGrade, JudgeVerdict, ungraded_meta
from app.tutor.judge_service import JudgeResult
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"

# Deterministic understanding texts used to trigger judge grades.
_GOOD = "to lessen or reduce"
_EASY = "to lessen or reduce in intensity, precisely"


class _AlwaysGoodJudge:
    """Scripted judge that always returns 'good' for any understanding text."""

    def grade(self, *, word_id: int, understanding: str) -> JudgeResult:
        verdict = JudgeVerdict(
            grade=JudgeGrade.good,
            correction="",
            matched_points=["correct"],
            missed_points=[],
            confidence=0.9,
            meta=ungraded_meta(model="fake", model_revision="rev-1", quantization="q4"),
        )
        return JudgeResult(graded=True, verdict=verdict)


@pytest.fixture
def seeded(app: FastAPI, db: Session) -> Iterator[Session]:
    """Import the fixture catalog (8 words) and override with a scripted judge."""
    import_from_adapter(db, FileCatalogAdapter(VALID))
    db.commit()
    app.dependency_overrides[get_judge_service] = lambda: _AlwaysGoodJudge()
    yield db
    app.dependency_overrides.pop(get_judge_service, None)


def _learn_word(client: TestClient, word_id: int, key: str) -> dict:
    """Helper: introduce a word via the review/learn path."""
    resp = client.post(
        "/api/v1/study/reviews",
        json={
            "word_id": word_id,
            "understanding_text": _GOOD,
            "idempotency_key": key,
            "mode": "learn",
        },
    )
    assert resp.status_code == 200, f"learn failed: {resp.json()}"
    return resp.json()


# ---------------------------------------------------------------------------
# Section counts
# ---------------------------------------------------------------------------


def test_fresh_section_counts_are_all_to_learn(client: TestClient, seeded: Session) -> None:
    """Before any word is introduced, all 8 words are in to_learn."""
    resp = client.get("/api/v1/study/sections")
    assert resp.status_code == 200
    body = resp.json()
    assert body["to_learn"] == 8
    assert body["learned"] == 0
    assert body["backlog"] == 0
    assert body["total"] == 8


def test_section_counts_reconcile_after_learning(client: TestClient, seeded: Session) -> None:
    """to_learn + learned + backlog == total for any combination of states."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    cogent = client.get("/api/v1/catalog/words/cogent").json()

    _learn_word(client, abate["id"], "sc-learn-1")
    _learn_word(client, cogent["id"], "sc-learn-2")

    resp = client.get("/api/v1/study/sections")
    assert resp.status_code == 200
    body = resp.json()
    assert body["to_learn"] + body["learned"] + body["backlog"] == body["total"]
    assert body["learned"] == 2
    assert body["to_learn"] == 6
    assert body["backlog"] == 0


def test_section_counts_update_after_backlog_move(client: TestClient, seeded: Session) -> None:
    """Moving a learned word to backlog shifts its section count."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    _learn_word(client, abate["id"], "sc-bl-learn")

    pre = client.get("/api/v1/study/sections").json()
    assert pre["learned"] == 1
    assert pre["backlog"] == 0

    move = client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_backlog"},
    )
    assert move.status_code == 200

    post = client.get("/api/v1/study/sections").json()
    assert post["learned"] == 0
    assert post["backlog"] == 1
    assert post["to_learn"] + post["learned"] + post["backlog"] == post["total"]


# ---------------------------------------------------------------------------
# Backlog move endpoint
# ---------------------------------------------------------------------------


def test_backlog_move_response_shape(client: TestClient, seeded: Session) -> None:
    """POST /study/backlog returns direction + section + scheduler_state."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    _learn_word(client, abate["id"], "bm-shape-learn")

    resp = client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_backlog"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["direction"] == "to_backlog"
    assert body["section"] == "backlog"
    assert "scheduler_state" in body
    ss = body["scheduler_state"]
    assert "state" in ss
    assert "reps" in ss
    assert "lapses" in ss


def test_move_to_backlog_removes_word_from_learned_section(
    client: TestClient, seeded: Session
) -> None:
    """A word moved to backlog no longer appears in the 'learned' section list."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    _learn_word(client, abate["id"], "bm-rm-learn")

    # Verify it is in learned first.
    learned_before = client.get("/api/v1/study/sections/learned").json()
    learned_ids = [w["id"] for w in learned_before["items"]]
    assert abate["id"] in learned_ids

    client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_backlog"},
    )

    learned_after = client.get("/api/v1/study/sections/learned").json()
    learned_ids_after = [w["id"] for w in learned_after["items"]]
    assert abate["id"] not in learned_ids_after


def test_move_to_backlog_puts_word_in_backlog_section(client: TestClient, seeded: Session) -> None:
    """A word moved to backlog appears in the 'backlog' section list."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    _learn_word(client, abate["id"], "bm-add-learn")

    client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_backlog"},
    )

    backlog_list = client.get("/api/v1/study/sections/backlog").json()
    backlog_ids = [w["id"] for w in backlog_list["items"]]
    assert abate["id"] in backlog_ids


def test_move_to_backlog_excludes_word_from_queue(
    client: TestClient, seeded: Session, frozen_clock: object
) -> None:
    """A backlogged word does not appear in the review queue."""
    import datetime as dt

    abate = client.get("/api/v1/catalog/words/abate").json()
    learn_result = _learn_word(client, abate["id"], "bm-q-learn")

    # Move to backlog.
    client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_backlog"},
    )

    # Advance time well past the due date so it would appear if not backlogged.
    from app.learning.clock import FixedClock

    if isinstance(frozen_clock, FixedClock):
        due_str = learn_result.get("scheduler_state", {}).get("due")
        if due_str:
            due_dt = dt.datetime.fromisoformat(due_str)
            frozen_clock.set(due_dt + dt.timedelta(days=10))

    queue = client.get("/api/v1/study/queue").json()
    queue_word_ids = [item["word_id"] for item in queue["items"]]
    assert abate["id"] not in queue_word_ids, (
        "backlogged word should not appear in the review queue"
    )


def test_return_to_learned_reverses_backlog(client: TestClient, seeded: Session) -> None:
    """return_to_learned moves the word back to the Learned section."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    _learn_word(client, abate["id"], "rtl-learn")

    # Move to backlog.
    client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_backlog"},
    )
    assert client.get("/api/v1/study/sections").json()["backlog"] == 1

    # Return to learned.
    resp = client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_learned"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["direction"] == "to_learned"
    assert body["section"] == "learned"

    counts = client.get("/api/v1/study/sections").json()
    assert counts["backlog"] == 0
    assert counts["learned"] == 1


def test_return_to_learned_word_reappears_in_learned_list(
    client: TestClient, seeded: Session
) -> None:
    """After return_to_learned, the word appears in the learned section list."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    _learn_word(client, abate["id"], "rtl-list-learn")

    client.post("/api/v1/study/backlog", json={"word_id": abate["id"], "direction": "to_backlog"})
    client.post("/api/v1/study/backlog", json={"word_id": abate["id"], "direction": "to_learned"})

    learned_list = client.get("/api/v1/study/sections/learned").json()
    ids = [w["id"] for w in learned_list["items"]]
    assert abate["id"] in ids


def test_backlog_move_idempotent_already_in_backlog(client: TestClient, seeded: Session) -> None:
    """Moving an already-backlogged word to backlog again is harmless (idempotent)."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    _learn_word(client, abate["id"], "idem-learn")

    client.post("/api/v1/study/backlog", json={"word_id": abate["id"], "direction": "to_backlog"})
    resp2 = client.post(
        "/api/v1/study/backlog", json={"word_id": abate["id"], "direction": "to_backlog"}
    )
    assert resp2.status_code == 200
    assert resp2.json()["section"] == "backlog"

    counts = client.get("/api/v1/study/sections").json()
    assert counts["backlog"] == 1


def test_backlog_move_never_introduced_word_returns_409(
    client: TestClient, seeded: Session
) -> None:
    """Moving a never-introduced word to backlog returns 409 word-not-introduced."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_backlog"},
    )
    assert resp.status_code == 409
    assert resp.headers["content-type"].startswith("application/problem+json")
    body = resp.json()
    assert body["type"] == "word-not-introduced"
    assert body["status"] == 409


def test_backlog_return_never_introduced_word_returns_409(
    client: TestClient, seeded: Session
) -> None:
    """return_to_learned on a never-introduced word also returns 409."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "to_learned"},
    )
    assert resp.status_code == 409
    assert resp.json()["type"] == "word-not-introduced"


def test_backlog_move_unknown_word_returns_404(client: TestClient, seeded: Session) -> None:
    """Moving a non-existent word returns 404."""
    resp = client.post(
        "/api/v1/study/backlog",
        json={"word_id": 999999, "direction": "to_backlog"},
    )
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_backlog_move_bad_direction_returns_422(client: TestClient, seeded: Session) -> None:
    """An invalid direction value fails Pydantic validation -> 422."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/backlog",
        json={"word_id": abate["id"], "direction": "sideways"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Section list endpoint
# ---------------------------------------------------------------------------


def test_section_list_to_learn_contains_all_words(client: TestClient, seeded: Session) -> None:
    """GET /study/sections/to_learn returns all 8 words before any are learned."""
    resp = client.get("/api/v1/study/sections/to_learn")
    assert resp.status_code == 200
    body = resp.json()
    assert body["section"] == "to_learn"
    assert body["total"] == 8
    assert len(body["items"]) == 8


def test_section_list_items_have_word_summary_shape(client: TestClient, seeded: Session) -> None:
    """Items in a section list have the WordSummary shape (id, slug, word, ...)."""
    resp = client.get("/api/v1/study/sections/to_learn")
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) > 0
    first = items[0]
    assert "id" in first
    assert "slug" in first
    assert "word" in first
    assert "group_number" in first
    assert "is_active" in first


def test_section_list_pagination_limit(client: TestClient, seeded: Session) -> None:
    """limit query param truncates the item list but total stays accurate."""
    resp = client.get("/api/v1/study/sections/to_learn?limit=3")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 8  # full count unaffected by limit
    assert len(body["items"]) == 3


def test_section_list_pagination_offset(client: TestClient, seeded: Session) -> None:
    """offset query param advances the page window."""
    all_resp = client.get("/api/v1/study/sections/to_learn?limit=8").json()
    all_ids = [w["id"] for w in all_resp["items"]]

    page2 = client.get("/api/v1/study/sections/to_learn?limit=4&offset=4").json()
    page2_ids = [w["id"] for w in page2["items"]]

    assert page2_ids == all_ids[4:]
    assert page2["total"] == 8


def test_section_list_beyond_total_returns_empty_items(client: TestClient, seeded: Session) -> None:
    """An offset larger than total returns an empty items list, total is still correct."""
    resp = client.get("/api/v1/study/sections/to_learn?offset=100")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 8
    assert body["items"] == []


def test_section_list_learned_empty_before_any_word_learned(
    client: TestClient, seeded: Session
) -> None:
    """Learned section is empty initially."""
    resp = client.get("/api/v1/study/sections/learned")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 0
    assert body["items"] == []


def test_section_list_backlog_empty_before_any_move(client: TestClient, seeded: Session) -> None:
    """Backlog section is empty initially."""
    resp = client.get("/api/v1/study/sections/backlog")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 0
    assert body["items"] == []


def test_section_list_learned_shows_introduced_words(client: TestClient, seeded: Session) -> None:
    """After introducing two words, learned section shows exactly those two."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    cogent = client.get("/api/v1/catalog/words/cogent").json()
    _learn_word(client, abate["id"], "sl-l1")
    _learn_word(client, cogent["id"], "sl-l2")

    resp = client.get("/api/v1/study/sections/learned")
    body = resp.json()
    assert body["total"] == 2
    ids = {w["id"] for w in body["items"]}
    assert abate["id"] in ids
    assert cogent["id"] in ids


def test_section_list_invalid_section_returns_422(client: TestClient, seeded: Session) -> None:
    """An unrecognised section name fails FastAPI enum validation -> 422."""
    resp = client.get("/api/v1/study/sections/garbage")
    assert resp.status_code == 422
