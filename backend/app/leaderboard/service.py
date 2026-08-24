"""Leaderboard sync client.

A thin, failure-tolerant client that derives a score snapshot from the existing
:class:`~app.analytics.metrics.MetricsReport` and POSTs it to a separately
deployed leaderboard service (see the ``gre_leaderboard`` repo). The core study
flow never depends on this: a network failure, timeout, missing URL, or missing
username all return a structured failure result and never raise.

Contract (POST {url}/scores), matching the leaderboard app's schema:
    {username, learned_words, introduced_words, total_reviews,
     overall_accuracy, retention_estimate?, streak_days?}

Rank metric is ``learned_words`` = mastered (Done) words = sum of per-group
``done`` (introduced review cards not currently due). This rewards genuine
retention, not mere activity.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.analytics.metrics import MetricsReport

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SyncResult:
    ok: bool
    detail: str
    name_taken: bool = False


class _Poster(Protocol):
    def post(self, url: str, *, json: dict[str, object]) -> httpx.Response: ...


def _derive_streak_days(report: MetricsReport) -> int:
    """Consecutive days ending at the most recent active day with reviews > 0.

    Uses the report's own daily_activity (already timezone-resolved by the
    analytics layer). Empty / no-activity history yields 0.
    """
    active_days = sorted(
        (d.day for d in report.daily_activity if d.reviews > 0),
        reverse=True,
    )
    if not active_days:
        return 0
    streak = 1
    cursor = active_days[0]
    for day in active_days[1:]:
        if day == cursor - dt.timedelta(days=1):
            streak += 1
            cursor = day
        else:
            break
    return streak


def build_payload(report: MetricsReport, username: str, token: str) -> dict[str, object]:
    """Map a metrics report to the leaderboard /scores body.

    The ``token`` proves ownership of ``username`` to the remote service; it is
    a secret and must never be logged or surfaced.
    """
    # "Learned" = all introduced words minus those parked in the backlog
    # (matches the app's Review-page Learned count), not just mastered/Done.
    learned_words = sum(g.introduced - g.backlog for g in report.group_completion)
    backlog_words = sum(g.backlog for g in report.group_completion)
    return {
        "username": username,
        "token": token,
        "learned_words": learned_words,
        "introduced_words": report.introduced_words,
        # The board's "Reviews" column shows the backlog count.
        "total_reviews": backlog_words,
        "overall_accuracy": report.overall_accuracy.accuracy or 0.0,
        "retention_estimate": report.retention_estimate,
        "streak_days": _derive_streak_days(report),
    }


@dataclass
class LeaderboardService:
    """Posts a derived score snapshot to the remote leaderboard.

    ``client`` is injectable so tests can pass a fake without a network. When
    omitted, a short-lived ``httpx.Client`` bounded by ``timeout`` is used.
    """

    base_url: str
    timeout: float = 10.0
    client: _Poster | None = None

    def sync(self, *, report: MetricsReport, username: str, token: str) -> SyncResult:
        username = username.strip()
        if not username:
            return SyncResult(ok=False, detail="No username set; choose a name to sync.")
        if not token:
            return SyncResult(ok=False, detail="Leaderboard is not configured.")
        if not self.base_url.strip():
            return SyncResult(ok=False, detail="Leaderboard is not configured.")

        payload = build_payload(report, username, token)
        url = f"{self.base_url.rstrip('/')}/scores"
        try:
            if self.client is not None:
                response = self.client.post(url, json=payload)
            else:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(url, json=payload)
            # A 409 means the display name is owned by someone else's token.
            if response.status_code == 409:
                return SyncResult(
                    ok=False,
                    name_taken=True,
                    detail="That name is already taken. Pick a different one.",
                )
            response.raise_for_status()
        except httpx.HTTPError as exc:  # network / timeout / other non-2xx
            # Never include the payload/token in the log line.
            logger.warning("Leaderboard sync failed: %s", type(exc).__name__)
            return SyncResult(ok=False, detail="Could not reach the leaderboard. Try again later.")
        return SyncResult(ok=True, detail="Score synced.")
