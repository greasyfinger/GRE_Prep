"""API tests for the analytics endpoints (plan status, metrics, settings, motivation)."""

from __future__ import annotations

from pathlib import Path

from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.db.session import get_session_factory
from app.tutor.judge_schemas import JudgeGrade, JudgeVerdict, ungraded_meta
from app.tutor.judge_service import JudgeResult
from fastapi import FastAPI
from fastapi.testclient import TestClient

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"


class _GoodJudge:
    def grade(self, *, word_id: int, understanding: str) -> JudgeResult:
        return JudgeResult(
            graded=True,
            verdict=JudgeVerdict(
                grade=JudgeGrade.good,
                correction="",
                confidence=0.9,
                meta=ungraded_meta(model="fake", model_revision="rev-1", quantization="q4"),
            ),
        )


def _import_catalog() -> None:
    factory = get_session_factory()
    session = factory()
    try:
        import_from_adapter(session, FileCatalogAdapter(VALID))
        session.commit()
    finally:
        session.close()


def test_plan_status_empty(client: TestClient) -> None:
    _import_catalog()
    resp = client.get("/api/v1/analytics/plan")
    assert resp.status_code == 200
    body = resp.json()
    assert body["introduced_words"] == 0
    assert body["total_words"] == 8  # fixture catalog size
    assert body["pace"] in {"on_track", "not_started"}
    assert isinstance(body["status_detail"], str)


def test_metrics_empty(client: TestClient) -> None:
    _import_catalog()
    resp = client.get("/api/v1/analytics/metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_reviews"] == 0
    assert body["overall_accuracy"]["accuracy"] is None
    assert body["retention_estimate"] is None
    assert body["group_completion"]  # groups present even with no progress


def test_metrics_after_reviews(app: FastAPI, client: TestClient) -> None:
    from app.api.deps import get_judge_service

    _import_catalog()
    app.dependency_overrides[get_judge_service] = lambda: _GoodJudge()
    try:
        # Learn 3 words via the real API so metrics reconcile with events.
        queue = client.get("/api/v1/study/queue").json()["items"]
        for i, item in enumerate(queue[:3]):
            r = client.post(
                "/api/v1/study/reviews",
                json={
                    "word_id": item["word_id"],
                    "understanding_text": "a correct understanding",
                    "idempotency_key": f"m{i}",
                    "mode": "learn",
                },
            )
            assert r.status_code == 200
        resp = client.get("/api/v1/analytics/metrics")
    finally:
        app.dependency_overrides.pop(get_judge_service, None)
    body = resp.json()
    assert body["total_reviews"] == 3
    assert body["introduced_words"] == 3
    assert body["overall_accuracy"]["total"] == 3
    assert body["overall_accuracy"]["correct"] == 3
    assert body["retention_estimate"] is not None


def test_update_plan_settings_round_trip(client: TestClient) -> None:
    _import_catalog()
    resp = client.put(
        "/api/v1/analytics/plan/settings",
        json={
            "timezone": "America/New_York",
            "study_days": [1, 2, 3, 4, 5],
            "daily_target": 5,
            "plan_start_date": "2026-01-01",
            "target_date": "2026-03-01",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["timezone"] == "America/New_York"
    assert body["study_days"] == [1, 2, 3, 4, 5]
    assert body["daily_target"] == 5
    assert body["target_date"] == "2026-03-01"

    # Reads back the same settings.
    got = client.get("/api/v1/analytics/plan/settings").json()
    assert got["timezone"] == "America/New_York"
    assert got["study_days"] == [1, 2, 3, 4, 5]
    assert got["daily_target"] == 5


def test_update_plan_rejects_bad_timezone(client: TestClient) -> None:
    _import_catalog()
    resp = client.put("/api/v1/analytics/plan/settings", json={"timezone": "Nowhere/Void"})
    assert resp.status_code == 422
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_update_plan_rejects_bad_study_days(client: TestClient) -> None:
    _import_catalog()
    resp = client.put("/api/v1/analytics/plan/settings", json={"study_days": [0, 9]})
    assert resp.status_code == 422


def test_motivation_progress_card_always_present(client: TestClient) -> None:
    _import_catalog()
    resp = client.get("/api/v1/analytics/motivation")
    assert resp.status_code == 200
    cards = resp.json()
    assert len(cards) >= 1
    kinds = {c["kind"] for c in cards}
    assert "progress" in kinds
    # progress card is first-party (not labeled generated, no attribution).
    progress = next(c for c in cards if c["kind"] == "progress")
    assert progress["generated"] is False
    assert progress["source_name"] is None
