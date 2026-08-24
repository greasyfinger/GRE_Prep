"""Tests for leaderboard identity on learner settings (token + username)."""

from __future__ import annotations

from app.learning.settings_service import (
    get_or_create_leaderboard_token,
    get_or_create_settings,
    update_plan,
)
from sqlalchemy.orm import Session


def test_token_generated_once_and_stable(db: Session) -> None:
    first = get_or_create_leaderboard_token(db)
    assert first  # non-empty
    assert len(first) >= 32  # secrets.token_urlsafe(32) => long
    # A second call returns the SAME token (generated once, then persisted).
    assert get_or_create_leaderboard_token(db) == first
    # And it's stored on the row.
    assert get_or_create_settings(db).leaderboard_token == first


def test_username_starts_unset(db: Session) -> None:
    # The display name is chosen in-app, not seeded from env; a fresh settings
    # row has no leaderboard username until the learner sets one.
    row = get_or_create_settings(db)
    assert row.leaderboard_username is None


def test_update_plan_sets_and_clears_username(db: Session) -> None:
    row = update_plan(db, leaderboard_username="alice")
    assert row.leaderboard_username == "alice"
    # Trims whitespace.
    row = update_plan(db, leaderboard_username="  bob  ")
    assert row.leaderboard_username == "bob"
    # Blank string clears (opts out).
    row = update_plan(db, leaderboard_username="")
    assert row.leaderboard_username is None
    # None leaves it unchanged.
    row = update_plan(db, leaderboard_username="carol")
    row = update_plan(db, daily_new_limit=5)
    assert row.leaderboard_username == "carol"
