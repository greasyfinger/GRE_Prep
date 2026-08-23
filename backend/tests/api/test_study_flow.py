"""End-to-end API workflow: import -> piles -> learn -> judge-graded review.

The learner submits the TEXT of their understanding; a deterministic FakeJudge
(injected via dependency override) grades it. No self-scoring, no real model.
Uses the frozen clock injected by the app fixture, advanced to make cards due.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.api.deps import get_judge_service
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.learning.clock import FixedClock
from app.tutor.judge_schemas import JudgeGrade, JudgeVerdict, ungraded_meta
from app.tutor.judge_service import JudgeResult, JudgeService
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"

# Map understanding text -> grade so tests pin the judge behavior deterministically.
_GOOD = "to lessen or reduce"
_EASY = "to lessen or reduce in intensity, precisely"
_WRONG = "to grow larger and more intense"


def _grade_for(text: str) -> JudgeGrade:
    if text == _WRONG:
        return JudgeGrade.again
    if text == _EASY:
        return JudgeGrade.easy
    return JudgeGrade.good


class _ScriptedJudge:
    """A JudgeService stand-in that grades by matching the understanding text."""

    def grade(self, *, word_id: int, understanding: str) -> JudgeResult:
        grade = _grade_for(understanding)
        verdict = JudgeVerdict(
            grade=grade,
            correction="" if grade is not JudgeGrade.again else "It means to lessen, not grow.",
            matched_points=[] if grade is JudgeGrade.again else ["to lessen"],
            missed_points=["means to lessen"] if grade is JudgeGrade.again else [],
            confidence=0.9,
            meta=ungraded_meta(model="fake", model_revision="rev-1", quantization="q4"),
        )
        return JudgeResult(graded=True, verdict=verdict)


@pytest.fixture
def seeded(app: FastAPI, db: Session) -> Iterator[Session]:
    """Import the fixture catalog and inject the scripted judge."""
    import_from_adapter(db, FileCatalogAdapter(VALID))
    db.commit()
    app.dependency_overrides[get_judge_service] = lambda: _ScriptedJudge()
    yield db
    app.dependency_overrides.pop(get_judge_service, None)


def _review(word_id: int, understanding: str, key: str, **kw: object) -> dict[str, object]:
    return {
        "word_id": word_id,
        "understanding_text": understanding,
        "idempotency_key": key,
        "mode": kw.get("mode", "recall"),
        **({"session_id": kw["session_id"]} if "session_id" in kw else {}),
    }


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
    queue = client.get("/api/v1/study/queue").json()
    assert queue["items"], "expected new words in the queue"
    first = queue["items"][0]
    assert first["reason"] == "new"
    slug = first["slug"]
    word_id = first["word_id"]

    session_resp = client.post("/api/v1/study/sessions", json={"kind": "learn"})
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    # Submit the learner's typed understanding; the judge grades it "good".
    submit = client.post(
        "/api/v1/study/reviews",
        json=_review(word_id, _GOOD, "learn-1", mode="learn", session_id=session_id),
    )
    assert submit.status_code == 200
    result = submit.json()
    assert result["graded"] is True
    assert result["created"] is True
    assert result["verdict"]["grade"] == "good"
    assert result["event"]["is_correct"] is True
    due_after = result["scheduler_state"]["due"]
    assert due_after is not None

    counts = client.get("/api/v1/catalog/piles").json()
    assert counts["not_done"] == 7
    assert counts["total"] == 8

    frozen_clock.set(dt.datetime.fromisoformat(due_after) + dt.timedelta(days=2))
    queue2 = client.get("/api/v1/study/queue").json()
    due_slugs = {
        i["slug"] for i in queue2["items"] if i["reason"] in ("overdue", "due_today", "learning")
    }
    assert slug in due_slugs

    review2 = client.post("/api/v1/study/reviews", json=_review(word_id, _GOOD, "review-2"))
    assert review2.status_code == 200
    assert review2.json()["scheduler_state"]["reps"] == 2


def test_wrong_understanding_enters_relearning(
    client: TestClient, seeded: Session, frozen_clock: FixedClock
) -> None:
    word = client.get("/api/v1/catalog/words/cogent").json()
    word_id = word["id"]

    # Learn it well (easy), then give a wrong understanding on review.
    client.post("/api/v1/study/reviews", json=_review(word_id, _EASY, "k-a", mode="learn"))
    resp = client.post("/api/v1/study/reviews", json=_review(word_id, _WRONG, "k-b"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["verdict"]["grade"] == "again"
    assert body["event"]["is_correct"] is False
    assert body["scheduler_state"]["state"] in ("relearning", "learning")


def test_duplicate_review_submission_is_idempotent(client: TestClient, seeded: Session) -> None:
    word = client.get("/api/v1/catalog/words/quell").json()
    payload = _review(word["id"], _GOOD, "dup-key", mode="learn")
    first = client.post("/api/v1/study/reviews", json=payload)
    assert first.status_code == 200
    assert first.json()["created"] is True
    first_event_id = first.json()["event"]["id"]
    first_reps = first.json()["scheduler_state"]["reps"]

    second = client.post("/api/v1/study/reviews", json=payload)
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert second.json()["event"]["id"] == first_event_id
    assert second.json()["scheduler_state"]["reps"] == first_reps


def test_human_override_corrects_the_judge_grade(client: TestClient, seeded: Session) -> None:
    word = client.get("/api/v1/catalog/words/quell").json()
    submit = client.post(
        "/api/v1/study/reviews", json=_review(word["id"], _GOOD, "ovr-1", mode="learn")
    )
    attempt_id = submit.json()["attempt_id"]
    # A human downgrades the grade to "again" (1).
    override = client.patch(f"/api/v1/study/attempts/{attempt_id}", json={"grade": 1})
    assert override.status_code == 200
    assert override.json()["effective_grade"] == 1


def test_review_unknown_word_uses_problem_contract(client: TestClient, seeded: Session) -> None:
    resp = client.post("/api/v1/study/reviews", json=_review(999999, _GOOD, "x", mode="learn"))
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_review_missing_understanding_is_422(client: TestClient, seeded: Session) -> None:
    # Empty understanding_text is a validation error (min_length=1).
    resp = client.post(
        "/api/v1/study/reviews",
        json={"word_id": 1, "understanding_text": "", "idempotency_key": "y", "mode": "learn"},
    )
    assert resp.status_code == 422
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.json()["title"] == "Request validation failed"


def test_reused_key_for_different_word_returns_conflict_not_500(
    client: TestClient, seeded: Session
) -> None:
    abate = client.get("/api/v1/catalog/words/abate").json()
    cogent = client.get("/api/v1/catalog/words/cogent").json()

    first = client.post(
        "/api/v1/study/reviews", json=_review(abate["id"], _GOOD, "shared", mode="learn")
    )
    assert first.status_code == 200

    conflict = client.post(
        "/api/v1/study/reviews", json=_review(cogent["id"], _GOOD, "shared", mode="learn")
    )
    assert conflict.status_code == 409
    assert conflict.headers["content-type"].startswith("application/problem+json")
    assert conflict.json()["type"] == "idempotency-key-conflict"

    reveal = client.get(f"/api/v1/study/reveal/{cogent['slug']}").json()
    assert reveal["scheduler_state"] is None


def test_review_with_unknown_session_id_uses_problem_contract(
    client: TestClient, seeded: Session
) -> None:
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/reviews",
        json=_review(abate["id"], _GOOD, "with-bad-session", mode="learn", session_id=999999),
    )
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")
    reveal = client.get(f"/api/v1/study/reveal/{abate['slug']}").json()
    assert reveal["scheduler_state"] is None


def test_judge_unavailable_records_ungraded_without_schedule_change(
    app: FastAPI, client: TestClient, seeded: Session
) -> None:
    # Override with a judge whose client is None -> ungraded path.
    app.dependency_overrides[get_judge_service] = lambda: JudgeService(seeded, client=None)
    try:
        abate = client.get("/api/v1/catalog/words/abate").json()
        resp = client.post(
            "/api/v1/study/reviews", json=_review(abate["id"], _GOOD, "ungraded-1", mode="learn")
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["graded"] is False
        assert body["verdict"] is None
        assert body["event"] is None
        # No schedule was created; the word is still Not Done.
        reveal = client.get(f"/api/v1/study/reveal/{abate['slug']}").json()
        assert reveal["scheduler_state"] is None
    finally:
        app.dependency_overrides[get_judge_service] = lambda: _ScriptedJudge()


def test_reviewing_a_never_introduced_word_is_rejected(client: TestClient, seeded: Session) -> None:
    # A recall review of a word that was never learned is a 409, not a new grade.
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post("/api/v1/study/reviews", json=_review(abate["id"], _GOOD, "nr-1"))
    assert resp.status_code == 409
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.json()["type"] == "word-not-introduced"
    # No schedule was created.
    reveal = client.get(f"/api/v1/study/reveal/{abate['slug']}").json()
    assert reveal["scheduler_state"] is None


def test_skip_applies_again_and_works_without_judge(
    app: FastAPI, client: TestClient, seeded: Session
) -> None:
    # Learn the word first (real state), then skip it on review with no judge.
    abate = client.get("/api/v1/catalog/words/abate").json()
    client.post("/api/v1/study/reviews", json=_review(abate["id"], _GOOD, "sk-learn", mode="learn"))

    app.dependency_overrides[get_judge_service] = lambda: JudgeService(seeded, client=None)
    try:
        resp = client.post(
            "/api/v1/study/skip", json={"word_id": abate["id"], "idempotency_key": "sk-1"}
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["graded"] is False
        assert body["event"]["mode"] == "skip"
        assert body["event"]["rating"] == 1  # Again
        assert body["event"]["is_correct"] is False
    finally:
        app.dependency_overrides[get_judge_service] = lambda: _ScriptedJudge()


def test_skip_of_never_introduced_word_is_rejected(client: TestClient, seeded: Session) -> None:
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/skip", json={"word_id": abate["id"], "idempotency_key": "sk-x"}
    )
    assert resp.status_code == 409
    assert resp.json()["type"] == "word-not-introduced"


def test_manual_promote_and_demote_move_piles_via_fsrs(
    client: TestClient, seeded: Session, frozen_clock: FixedClock
) -> None:
    # Learn well (easy) so it becomes a review card, then promote it to Done.
    cogent = client.get("/api/v1/catalog/words/cogent").json()
    learn = client.post(
        "/api/v1/study/reviews", json=_review(cogent["id"], _EASY, "mp-learn", mode="learn")
    )
    assert learn.json()["scheduler_state"]["state"] == "review"

    promote = client.post(
        "/api/v1/study/moves",
        json={"word_id": cogent["id"], "direction": "promote", "idempotency_key": "mp-1"},
    )
    assert promote.status_code == 200
    body = promote.json()
    assert body["event"]["mode"] == "manual_promote"
    assert body["event"]["rating"] == 3  # Good
    assert body["scheduler_state"]["due"] is not None

    # Now demote it: applies Again, which makes it due/relearning (Revision).
    demote = client.post(
        "/api/v1/study/moves",
        json={"word_id": cogent["id"], "direction": "demote", "idempotency_key": "md-1"},
    )
    assert demote.status_code == 200
    dbody = demote.json()
    assert dbody["event"]["mode"] == "manual_demote"
    assert dbody["event"]["rating"] == 1  # Again
    assert dbody["scheduler_state"]["state"] in ("learning", "relearning")


def test_manual_move_of_never_introduced_word_is_rejected(
    client: TestClient, seeded: Session
) -> None:
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/moves",
        json={"word_id": abate["id"], "direction": "promote", "idempotency_key": "mm-x"},
    )
    assert resp.status_code == 409
    assert resp.json()["type"] == "word-not-introduced"


def test_manual_move_bad_direction_is_422(client: TestClient, seeded: Session) -> None:
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/moves",
        json={"word_id": abate["id"], "direction": "sideways", "idempotency_key": "mm-y"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Workstream B: intuition-check + mark-learned
# ---------------------------------------------------------------------------


def test_intuition_check_does_not_create_schedule_or_events(
    client: TestClient, seeded: Session
) -> None:
    """Intuition check MUST NOT create SchedulerState, ReviewEvent, or attempt."""
    from app.learning.models import ReviewEvent, SchedulerState
    from sqlalchemy import select

    abate = client.get("/api/v1/catalog/words/abate").json()
    word_id = abate["id"]

    resp = client.post(
        "/api/v1/study/intuition",
        json={"word_id": word_id, "guess_text": _GOOD},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is True
    assert body["close"] is True  # _GOOD maps to JudgeGrade.good → close
    assert isinstance(body["note"], str)

    # Critical: no side effects.
    state = seeded.scalars(
        select(SchedulerState).where(SchedulerState.word_id == word_id)
    ).one_or_none()
    assert state is None, "intuition_check must not create SchedulerState"

    events = seeded.scalars(select(ReviewEvent).where(ReviewEvent.word_id == word_id)).all()
    assert len(events) == 0, "intuition_check must not create ReviewEvent"


def test_intuition_check_wrong_guess_returns_close_false(
    client: TestClient, seeded: Session
) -> None:
    abate = client.get("/api/v1/catalog/words/abate").json()
    resp = client.post(
        "/api/v1/study/intuition",
        json={"word_id": abate["id"], "guess_text": _WRONG},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is True
    assert body["close"] is False


def test_intuition_check_offline_returns_available_false(
    app: FastAPI, client: TestClient, seeded: Session
) -> None:
    """When judge has no client configured, available=false, no error."""
    from app.tutor.judge_service import JudgeService

    app.dependency_overrides[get_judge_service] = lambda: JudgeService(seeded, client=None)
    try:
        abate = client.get("/api/v1/catalog/words/abate").json()
        resp = client.post(
            "/api/v1/study/intuition",
            json={"word_id": abate["id"], "guess_text": _GOOD},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["available"] is False
        assert body["close"] is None
    finally:
        app.dependency_overrides[get_judge_service] = lambda: _ScriptedJudge()


def test_intuition_check_unknown_word_is_404(client: TestClient, seeded: Session) -> None:
    resp = client.post(
        "/api/v1/study/intuition",
        json={"word_id": 999999, "guess_text": _GOOD},
    )
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_mark_learned_introduces_word_and_appears_in_learned_section(
    client: TestClient, seeded: Session
) -> None:
    """mark-learned moves word from To Learn to Learned (pile not_done → revision/done)."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    word_id = abate["id"]

    # Before: word is not introduced.
    reveal_before = client.get(f"/api/v1/study/reveal/{abate['slug']}").json()
    assert reveal_before["scheduler_state"] is None

    resp = client.post(
        "/api/v1/study/mark-learned",
        json={"word_id": word_id, "idempotency_key": "ml-1"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["created"] is True
    assert body["event"]["mode"] == "mark_learned"
    assert body["event"]["rating"] == 3  # Good = 3
    assert body["scheduler_state"]["state"] in ("learning", "review")
    assert body["scheduler_state"]["due"] is not None

    # After: word is now introduced → appears in a non-zero pile.
    piles = client.get("/api/v1/catalog/piles").json()
    assert piles["not_done"] == 7  # one word moved out of To Learn
    assert piles["revision"] + piles["done"] >= 1  # now in learned piles


def test_mark_learned_idempotency(client: TestClient, seeded: Session) -> None:
    """Repeated mark-learned call with same key returns original result (created=False)."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    word_id = abate["id"]

    first = client.post(
        "/api/v1/study/mark-learned",
        json={"word_id": word_id, "idempotency_key": "ml-idem"},
    )
    assert first.status_code == 200
    assert first.json()["created"] is True
    first_event_id = first.json()["event"]["id"]

    second = client.post(
        "/api/v1/study/mark-learned",
        json={"word_id": word_id, "idempotency_key": "ml-idem"},
    )
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert second.json()["event"]["id"] == first_event_id


def test_mark_learned_already_introduced_is_idempotent_noop(
    client: TestClient, seeded: Session
) -> None:
    """If word is already introduced (via submit_review), mark-learned is a no-op."""
    abate = client.get("/api/v1/catalog/words/abate").json()
    word_id = abate["id"]

    # Introduce via the judge-graded path first.
    learn = client.post(
        "/api/v1/study/reviews",
        json=_review(word_id, _GOOD, "prior-learn", mode="learn"),
    )
    assert learn.status_code == 200
    state_after_learn = learn.json()["scheduler_state"]

    # Now call mark-learned: should be a no-op.
    ml = client.post(
        "/api/v1/study/mark-learned",
        json={"word_id": word_id, "idempotency_key": "ml-noop"},
    )
    assert ml.status_code == 200
    body = ml.json()
    assert body["created"] is False
    # State should match what it was after the judge-graded learn.
    assert body["scheduler_state"]["state"] == state_after_learn["state"]


def test_mark_learned_unknown_word_is_404(client: TestClient, seeded: Session) -> None:
    resp = client.post(
        "/api/v1/study/mark-learned",
        json={"word_id": 999999, "idempotency_key": "ml-404"},
    )
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/problem+json")
