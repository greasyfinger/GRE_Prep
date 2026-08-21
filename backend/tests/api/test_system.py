"""Integration tests for health, readiness, and version endpoints."""

from __future__ import annotations

from app import __version__
from app.db.session import get_session
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError


def test_health_is_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_checks_database(client: TestClient) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    body = response.json()
    assert body == {"status": "ready", "database": "ok"}


def test_ready_returns_503_problem_when_database_down(app: FastAPI) -> None:
    """A DB failure must surface as a structured 503, not an unhandled 500."""

    class _BrokenSession:
        def execute(self, *_args: object, **_kwargs: object) -> None:
            raise OperationalError("SELECT 1", {}, Exception("database is locked"))

    def _broken_session() -> object:
        yield _BrokenSession()

    app.dependency_overrides[get_session] = _broken_session
    try:
        with TestClient(app) as test_client:
            response = test_client.get("/api/v1/ready")
    finally:
        app.dependency_overrides.pop(get_session, None)

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 503
    assert body["type"] == "not-ready"


def test_version_reports_metadata(client: TestClient) -> None:
    response = client.get("/api/v1/version")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "gre-prep-backend"
    assert body["version"] == __version__
    assert body["environment"] == "test"


def test_openapi_is_served(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "GRE Prep API"
    assert "/api/v1/health" in schema["paths"]


def test_unknown_route_uses_problem_contract(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 404
    assert body["title"] == "Not found"
