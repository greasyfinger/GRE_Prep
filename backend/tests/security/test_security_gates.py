"""Security & privacy gate tests (P6-003).

Assert the localhost-first posture and the tutor's inability to escape its
source/tool allowlists, at the unit/API level. The end-to-end shell gates
(`scripts/security-check.sh`, `scripts/offline-smoke.sh`) drive these plus repo
scans and an offline study smoke; this module keeps the invariants pinned as
fast, deterministic tests.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from app.config import Settings, load_settings
from app.tutor.tools import (
    ALLOWLISTED_TOOL_NAMES,
    ToolArgumentError,
    ToolAuthorizationError,
    authorize_tool,
    execute_tool,
)
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# tests/security/ -> tests/ -> backend/ -> repo root.
BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent


# --- localhost binding + CORS ------------------------------------------------


def test_default_host_is_localhost() -> None:
    """The service binds to loopback by default (localhost security boundary)."""
    settings = Settings()
    assert settings.host in {"127.0.0.1", "localhost", "::1"}


def test_default_cors_origins_are_localhost_only() -> None:
    settings = Settings()
    for origin in settings.cors_origin_list:
        assert "localhost" in origin or "127.0.0.1" in origin, origin


def test_cors_does_not_allow_credentials() -> None:
    """Credentialed cross-origin requests are disabled (no cookie/CSRF surface)."""
    from app.main import create_app

    app = create_app(Settings(env="test", cors_origins="http://localhost:5173"))
    # Locate the CORS middleware and confirm credentials are off.
    cors = [m for m in app.user_middleware if "CORSMiddleware" in str(m.cls)]
    assert cors, "CORS middleware must be installed"
    assert cors[0].kwargs.get("allow_credentials") is False


def test_unlisted_origin_is_not_reflected(client: TestClient) -> None:
    """An origin outside the allowlist is not echoed back as allowed."""
    resp = client.get(
        "/api/v1/health", headers={"Origin": "https://evil.example.com"}
    )
    # Starlette only adds the allow-origin header for allowed origins.
    assert resp.headers.get("access-control-allow-origin") != "https://evil.example.com"


# --- input limits ------------------------------------------------------------


def test_review_idempotency_key_length_is_bounded(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/study/reviews",
        json={
            "word_id": 1,
            "rating": 3,
            "idempotency_key": "x" * 5000,  # exceeds max_length=100
            "mode": "learn",
        },
    )
    assert resp.status_code == 422


def test_pagination_limit_is_capped(client: TestClient) -> None:
    resp = client.get("/api/v1/catalog/piles/not_done?limit=100000")
    assert resp.status_code == 422


def test_tutor_instruction_length_is_bounded(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/tutor/abate",
        json={"action": "explain", "instruction": "x" * 10000},
    )
    assert resp.status_code == 422


# --- tutor cannot escape source/tool allowlists ------------------------------


def test_only_semantic_lookup_tools_exist() -> None:
    # No fetch-url / shell / code / filesystem / progress-write tool exists.
    assert {"lookup_etymology", "lookup_lexical_relations"} == ALLOWLISTED_TOOL_NAMES


def test_arbitrary_tool_names_are_refused() -> None:
    for name in ["fetch_url", "shell", "exec", "write_file", "submit_review", "http_get"]:
        with pytest.raises(ToolAuthorizationError):
            authorize_tool(name)


def test_execute_refuses_non_allowlisted_tool(db: Session) -> None:
    with pytest.raises(ToolAuthorizationError):
        execute_tool(db, "fetch_url", {"url": "https://evil.example.com"})


def test_tool_arguments_reject_unexpected_fields(db: Session) -> None:
    # WordLookupArgs forbids extras, so a smuggled 'url' arg is rejected.
    with pytest.raises(ToolArgumentError):
        execute_tool(db, "lookup_etymology", {"word": "abate", "url": "http://x"})


# --- secrets / dataset / model artifacts are not committed -------------------


def test_gitignore_excludes_sensitive_artifacts() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ["*.db", ".env", "models/", "*.safetensors", "artifacts/*"]:
        assert pattern in gitignore, f"gitignore must exclude {pattern}"


def test_env_example_has_no_real_secret_values() -> None:
    """.env.example must be a template, not carry a populated secret."""
    example = BACKEND_ROOT / ".env.example"
    if not example.exists():
        pytest.skip(".env.example not present")
    text = example.read_text(encoding="utf-8")
    # No line should assign a long opaque token-like value.
    for line in text.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            _, _, value = line.partition("=")
            value = value.strip().strip("\"'")
            assert len(value) < 40 or not value.isalnum(), (
                f"suspicious secret in .env.example: {line}"
            )


def test_production_requires_non_default_config_is_documented() -> None:
    """A production env still binds localhost unless explicitly overridden."""
    settings = load_settings(env="production")
    assert settings.host == "127.0.0.1"
