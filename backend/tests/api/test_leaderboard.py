"""API tests for POST /api/v1/leaderboard/sync.

The endpoint reads module-level settings (URL) and the learner's username+token
from the DB. We patch the outbound LeaderboardService in the router module so no
real network is touched, and exercise disabled / no-username / success / 409 /
token-never-leaked branches.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from app.api.v1 import leaderboard as lb_router
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.leaderboard.service import SyncResult
from app.learning.settings_service import update_plan
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
VALID = FIXTURES / "vocabulary.json"


@pytest.fixture
def seeded(app: FastAPI, db: Session) -> Iterator[Session]:
    import_from_adapter(db, FileCatalogAdapter(VALID))
    db.commit()
    yield db


class _Settings:
    def __init__(self, *, url: str) -> None:
        self.leaderboard_url = url
        self.leaderboard_timeout_seconds = 10.0

    @property
    def leaderboard_enabled(self) -> bool:
        return bool(self.leaderboard_url.strip())


def test_sync_disabled_is_noop_not_error(
    client: TestClient, seeded: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lb_router, "get_settings", lambda: _Settings(url=""))
    resp = client.post("/api/v1/leaderboard/sync")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert "configured" in body["detail"].lower()


def test_sync_enabled_but_no_username(
    client: TestClient, seeded: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lb_router, "get_settings", lambda: _Settings(url="https://lb.example.com"))
    # No username set on the learner row yet.
    resp = client.post("/api/v1/leaderboard/sync")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert "username" in body["detail"].lower()


def test_sync_success_sends_token_but_never_returns_it(
    client: TestClient, seeded: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lb_router, "get_settings", lambda: _Settings(url="https://lb.example.com"))
    update_plan(seeded, leaderboard_username="alice")
    seeded.commit()

    seen: dict[str, str] = {}

    class _FakeService:
        def __init__(self, *, base_url: str, timeout: float) -> None:
            pass

        def sync(self, *, report: object, username: str, token: str) -> SyncResult:
            seen["username"] = username
            seen["token"] = token
            return SyncResult(ok=True, detail="Score synced.")

    monkeypatch.setattr(lb_router, "LeaderboardService", _FakeService)
    resp = client.post("/api/v1/leaderboard/sync")
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"ok": True, "detail": "Score synced.", "name_taken": False}
    # The service received a real, non-empty token...
    assert seen["username"] == "alice"
    assert seen["token"]
    # ...but the token must NEVER appear in the API response.
    assert seen["token"] not in resp.text
    assert "token" not in body


def test_sync_name_taken_maps_to_409_flag(
    client: TestClient, seeded: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lb_router, "get_settings", lambda: _Settings(url="https://lb.example.com"))
    update_plan(seeded, leaderboard_username="taken_name")
    seeded.commit()

    class _FakeService:
        def __init__(self, *, base_url: str, timeout: float) -> None:
            pass

        def sync(self, *, report: object, username: str, token: str) -> SyncResult:
            return SyncResult(ok=False, name_taken=True, detail="That name is already taken.")

    monkeypatch.setattr(lb_router, "LeaderboardService", _FakeService)
    resp = client.post("/api/v1/leaderboard/sync")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["name_taken"] is True


def test_username_editable_via_plan_settings_and_token_never_exposed(
    client: TestClient, seeded: Session
) -> None:
    # PUT sets the username; GET returns it.
    put = client.put("/api/v1/analytics/plan/settings", json={"leaderboard_username": "dave"})
    assert put.status_code == 200
    assert put.json()["leaderboard_username"] == "dave"

    get = client.get("/api/v1/analytics/plan/settings")
    assert get.status_code == 200
    assert get.json()["leaderboard_username"] == "dave"

    # The owner token must never surface in any settings response, even after a
    # sync has minted one.
    assert "leaderboard_token" not in put.json()
    assert "leaderboard_token" not in get.json()
    assert "token" not in get.text.lower()
