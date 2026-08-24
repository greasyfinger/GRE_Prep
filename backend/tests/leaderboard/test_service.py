"""Tests for the leaderboard sync client (no real network)."""

from __future__ import annotations

import datetime as dt

import httpx
import pytest
from app.analytics.metrics import AccuracyStats, DailyActivity, GroupCompletion, MetricsReport
from app.leaderboard.service import LeaderboardService, build_payload


def _report(
    *,
    daily_activity: list[DailyActivity] | None = None,
    group_completion: list[GroupCompletion] | None = None,
) -> MetricsReport:
    if daily_activity is None:
        daily_activity = [
            DailyActivity(day=dt.date(2026, 1, 1), reviews=5, correct=4, introduced=2),
            DailyActivity(day=dt.date(2025, 12, 31), reviews=3, correct=3, introduced=0),
            DailyActivity(day=dt.date(2025, 12, 29), reviews=2, correct=1, introduced=0),  # gap
        ]
    if group_completion is None:
        group_completion = [
            GroupCompletion(group_number=1, total=4, introduced=4, done=3, backlog=0),
            GroupCompletion(group_number=2, total=4, introduced=2, done=1, backlog=1),
        ]
    return MetricsReport(
        generated_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
        active_words=10,
        introduced_words=6,
        total_reviews=42,
        overall_accuracy=AccuracyStats(total=42, correct=33),
        recent_accuracy=AccuracyStats(total=10, correct=8),
        recent_window=10,
        retention_estimate=0.87,
        confidence_distribution={},
        group_completion=group_completion,
        daily_activity=daily_activity,
    )


class _FakePoster:
    def __init__(self, *, raise_error: bool = False, status: int = 200) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []
        self._raise = raise_error
        self._status = status

    def post(self, url: str, *, json: dict[str, object]) -> httpx.Response:
        self.calls.append((url, json))
        if self._raise:
            raise httpx.ConnectError("boom")
        return httpx.Response(self._status, json={"ok": True}, request=httpx.Request("POST", url))


def test_build_payload_uses_done_as_learned() -> None:
    payload = build_payload(_report(), "alice", "tok-secret")
    # learned = sum of per-group (introduced - backlog) = (4-0) + (2-1) = 5
    assert payload["learned_words"] == 5
    assert payload["introduced_words"] == 6
    # total_reviews carries the backlog count: (0) + (1) = 1
    assert payload["total_reviews"] == 1
    assert payload["overall_accuracy"] == pytest.approx(33 / 42)
    assert payload["retention_estimate"] == 0.87
    assert payload["username"] == "alice"
    assert payload["token"] == "tok-secret"


def test_streak_counts_consecutive_days_ending_at_latest() -> None:
    # 2026-01-01 and 2025-12-31 are consecutive; 2025-12-29 breaks it => streak 2.
    assert build_payload(_report(), "alice", "t")["streak_days"] == 2


def test_streak_zero_with_no_activity() -> None:
    assert build_payload(_report(daily_activity=[]), "alice", "t")["streak_days"] == 0


def test_sync_posts_to_scores_and_succeeds() -> None:
    poster = _FakePoster()
    svc = LeaderboardService(base_url="https://lb.example.com/", client=poster)
    result = svc.sync(report=_report(), username="alice", token="tok-secret")
    assert result.ok is True
    assert poster.calls[0][0] == "https://lb.example.com/scores"
    assert poster.calls[0][1]["username"] == "alice"
    assert poster.calls[0][1]["token"] == "tok-secret"


def test_sync_409_maps_to_name_taken() -> None:
    poster = _FakePoster(status=409)
    svc = LeaderboardService(base_url="https://lb.example.com", client=poster)
    result = svc.sync(report=_report(), username="alice", token="tok")
    assert result.ok is False
    assert result.name_taken is True
    assert "taken" in result.detail.lower()


def test_sync_network_failure_returns_failure_without_raising() -> None:
    poster = _FakePoster(raise_error=True)
    svc = LeaderboardService(base_url="https://lb.example.com", client=poster)
    result = svc.sync(report=_report(), username="alice", token="tok")
    assert result.ok is False
    assert result.name_taken is False
    assert "leaderboard" in result.detail.lower()


def test_sync_blank_username_makes_no_request() -> None:
    poster = _FakePoster()
    svc = LeaderboardService(base_url="https://lb.example.com", client=poster)
    result = svc.sync(report=_report(), username="   ", token="tok")
    assert result.ok is False
    assert poster.calls == []
