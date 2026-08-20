"""Tests for typed configuration and actionable validation errors."""

from __future__ import annotations

import pytest
from app.config import Settings, load_settings


def test_defaults_are_localhost_sqlite() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.host == "127.0.0.1"
    assert settings.is_sqlite
    assert settings.env == "development"


def test_cors_origins_parsed_to_list() -> None:
    settings = Settings(cors_origins="http://a.test, http://b.test ,", _env_file=None)  # type: ignore[call-arg]
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_invalid_port_message_is_actionable() -> None:
    with pytest.raises(ValueError) as exc:
        load_settings(port=70000, _env_file=None)
    message = str(exc.value)
    assert "Invalid backend configuration" in message
    assert "GRE_PORT" in message


def test_empty_database_url_is_actionable() -> None:
    with pytest.raises(ValueError) as exc:
        load_settings(database_url="   ", _env_file=None)
    message = str(exc.value)
    assert "GRE_DATABASE_URL" in message


def test_non_url_database_url_rejected() -> None:
    with pytest.raises(ValueError) as exc:
        load_settings(database_url="not-a-url", _env_file=None)
    assert "SQLAlchemy URL" in str(exc.value)
