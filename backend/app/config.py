"""Typed application configuration.

Configuration is read from the environment (prefix ``GRE_``) and an optional
``.env`` file. Invalid configuration fails fast with an actionable message so a
misconfigured deployment never starts in a surprising state.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from typing import Literal

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "production"]


class Settings(BaseSettings):
    """Runtime settings for the backend service."""

    model_config = SettingsConfigDict(
        env_prefix="GRE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: Environment = "development"

    # Persistence. Default is a local SQLite file relative to the working dir.
    database_url: str = Field(default="sqlite:///./gre_prep.db")

    # HTTP server binding. Localhost is the initial security boundary.
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8000, ge=1, le=65535)

    # Comma-separated list of allowed CORS origins.
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    # Study defaults.
    daily_new_limit: int = Field(default=10, ge=0, le=1000)

    # Optional OpenAI-compatible MLX tutor server. Empty string disables it
    # (the core study flow works with the tutor unavailable).
    tutor_base_url: str = Field(default="")
    tutor_model_name: str = Field(default="local-mlx")
    tutor_model_revision: str = Field(default="unpinned")
    tutor_quantization: str = Field(default="4bit")
    tutor_timeout_seconds: float = Field(default=30.0, gt=0, le=300)

    # Optional shared leaderboard. Empty URL disables the feature entirely
    # (sync becomes a no-op); the core study flow never depends on it. The
    # display name is chosen in the app (LearnerSettings.leaderboard_username),
    # not via env — there is deliberately no username env var.
    leaderboard_url: str = Field(default="")
    leaderboard_timeout_seconds: float = Field(default=10.0, gt=0, le=120)

    # Enables a test-only clock control endpoint for deterministic browser
    # tests. MUST remain off outside E2E; never enabled in production.
    enable_test_clock: bool = Field(default=False)

    # Enables a deterministic, keyword-matching judge (no model/network) so
    # browser tests can exercise judge-driven grading without a running MLX
    # server. MUST remain off outside E2E; never enabled in production.
    enable_test_judge: bool = Field(default=False)

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("GRE_DATABASE_URL must not be empty")
        # Keep this SQLite-focused for the MVP but give a clear message.
        if "://" not in value:
            raise ValueError(
                f"GRE_DATABASE_URL {value!r} is not a SQLAlchemy URL "
                "(expected e.g. 'sqlite:///./gre_prep.db')"
            )
        return value

    @model_validator(mode="after")
    def _forbid_test_hooks_in_production(self) -> Settings:
        """Refuse to start with test-only hooks enabled in production.

        The test-support router (mounted only when ``enable_test_clock`` is
        true) exposes unauthenticated endpoints that set the server clock and
        delete all learner state (``reset-progress``), which would violate the
        append-only review invariant. ``enable_test_judge`` replaces the real
        LLM judge with a deterministic keyword matcher, which must never grade a
        real learner. Both "MUST remain off outside E2E"; this validator makes
        that a hard, fail-fast guarantee instead of a comment.
        """
        if self.enable_test_clock and self.env == "production":
            raise ValueError(
                "GRE_ENABLE_TEST_CLOCK must not be enabled when GRE_ENV=production "
                "(the test-support router exposes clock control and a destructive "
                "progress-reset endpoint)"
            )
        if self.enable_test_judge and self.env == "production":
            raise ValueError(
                "GRE_ENABLE_TEST_JUDGE must not be enabled when GRE_ENV=production "
                "(it replaces the real LLM judge with a deterministic stub)"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def leaderboard_enabled(self) -> bool:
        """True only when a remote leaderboard URL is configured."""
        return bool(self.leaderboard_url.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings, converting validation errors to a clear exit.

    Called at process start (and via FastAPI dependency). A configuration
    problem prints an actionable message and exits non-zero rather than raising
    a raw traceback.
    """
    try:
        return Settings()
    except ValidationError as exc:  # pragma: no cover - exercised via load_settings
        message = _format_validation_error(exc)
        print(message, file=sys.stderr)
        raise SystemExit(2) from exc


def load_settings(**overrides: object) -> Settings:
    """Construct settings directly (used by tests) with a clear error message.

    Unlike :func:`get_settings`, this raises ``ValueError`` with a formatted,
    actionable message instead of exiting, so it can be asserted in tests.
    """
    try:
        return Settings(**overrides)  # type: ignore[arg-type]
    except ValidationError as exc:
        raise ValueError(_format_validation_error(exc)) from exc


def _format_validation_error(exc: ValidationError) -> str:
    lines = ["Invalid backend configuration:"]
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"]) or "(root)"
        env_var = f"GRE_{location.upper()}" if location != "(root)" else "(root)"
        lines.append(f"  - {env_var}: {error['msg']}")
    lines.append("Set the variables above (see backend/.env.example) and retry.")
    return "\n".join(lines)
