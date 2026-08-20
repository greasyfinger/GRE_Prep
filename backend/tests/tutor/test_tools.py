"""Allowlisted tutor tools (P4-005): the allowlist is the safety boundary."""

from __future__ import annotations

import pytest
from app.tutor.tools import (
    ALLOWLISTED_TOOL_NAMES,
    MAX_TOOL_RESULT_CHARS,
    ToolArgumentError,
    ToolAuthorizationError,
    authorize_tool,
    execute_tool,
)
from sqlalchemy.orm import Session


def test_only_two_semantic_tools_are_allowlisted() -> None:
    assert {"lookup_etymology", "lookup_lexical_relations"} == ALLOWLISTED_TOOL_NAMES
    # No I/O / mutation / code tool names exist in the registry.
    for forbidden in ("fetch_url", "http_get", "run_shell", "eval", "write_file", "sql"):
        assert forbidden not in ALLOWLISTED_TOOL_NAMES


def test_authorize_refuses_unknown_tool() -> None:
    with pytest.raises(ToolAuthorizationError):
        authorize_tool("fetch_url")


def test_execute_refuses_unknown_tool(seeded: Session) -> None:
    with pytest.raises(ToolAuthorizationError):
        execute_tool(seeded, "delete_everything", {"x": 1})


def test_execute_validates_arguments(seeded: Session) -> None:
    # Non-dict args.
    with pytest.raises(ToolArgumentError):
        execute_tool(seeded, "lookup_etymology", "not-a-dict")
    # Missing required "word".
    with pytest.raises(ToolArgumentError):
        execute_tool(seeded, "lookup_etymology", {})
    # Extra fields are forbidden by the args model.
    with pytest.raises(ToolArgumentError):
        execute_tool(seeded, "lookup_etymology", {"word": "abate", "url": "http://x"})


def test_etymology_lookup_returns_sourced_facts(seeded: Session) -> None:
    out = execute_tool(seeded, "lookup_etymology", {"word": "abate"})
    assert "battuere" in out
    assert len(out) <= MAX_TOOL_RESULT_CHARS


def test_missing_etymology_is_explicit(seeded: Session) -> None:
    out = execute_tool(seeded, "lookup_etymology", {"word": "candor"})
    assert "No verified etymology available." in out


def test_relations_lookup_returns_grouped(seeded: Session) -> None:
    out = execute_tool(seeded, "lookup_lexical_relations", {"word": "abate"})
    assert "synonym" in out


def test_lookup_out_of_catalog_word_is_safe(seeded: Session) -> None:
    out = execute_tool(seeded, "lookup_etymology", {"word": "notarealword"})
    assert "not in catalog" in out
