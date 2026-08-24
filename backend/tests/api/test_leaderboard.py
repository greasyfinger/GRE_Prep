"""API tests for POST /api/v1/leaderboard/sync.

The endpoint reads module-level settings and constructs a LeaderboardService.
We patch both in the router module so no real network is touched and we can
exercise the disabled / enabled / failure branches.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from app.api.v1 import leaderboard as lb_router
from app.catalog.adapters import FileCatalogAdapter
from app.catalog.importer import import_from_adapter
from app.leaderboard.service import SyncResult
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
    def __init__(self, *, url: str, username: str) -> None:
        self.leaderboard_url = url
        self.username = username
        self.leaderboard_timeout_seconds = 10.0

    @property
    def leaderboard_enabled(self) -> bool:
        return bool(self.leaderboard_url.strip())


def test_sync_disabled_is_noop_not_error(
    client: TestClient, seeded: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lb_router, "get_settings", lambda: _Settings(url="", username="alice"))
    resp = client.post("/api/v1/leaderboard/sync")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert "configured" in body["detail"].lower()


def test_sync_enabled_success(
    client: TestClient, seeded: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        lb_router, "get_settings", lambda: _Settings(url="https://lb.example.com", username="alice")
    )

    calls: list[str] = []

    class _FakeService:
        def __init__(self, *, base_url: str, timeout: float) -> None:
            calls.append(base_url)

        def sync(self, *, report: object, username: str) -> SyncResult:
            assert username == "alice"
            return SyncResult(ok=True, detail="Score synced.")

    monkeypatch.setattr(lb_router, "LeaderboardService", _FakeService)
    resp = client.post("/api/v1/leaderboard/sync")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "detail": "Score synced."}
    assert calls == ["https://lb.example.com"]


def test_sync_enabled_but_no_username(
    client: TestClient, seeded: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        lb_router, "get_settings", lambda: _Settings(url="https://lb.example.com", username="")
    )
    # Real service runs; blank username short-circuits before any HTTP call.
    resp = client.post("/api/v1/leaderboard/sync")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert "username" in body["detail"].lower()
