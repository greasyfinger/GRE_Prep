"""Leaderboard API: push the current score snapshot to the remote service.

Fully opt-in. When ``leaderboard_url`` is unset the endpoint is a no-op that
returns ``{ok: false, detail: ...}`` (HTTP 200) — never an error — so the
frontend can call it safely and the core study flow never depends on it.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.analytics.metrics import MetricsService
from app.api.deps import get_clock
from app.api.v1.schemas import LeaderboardSyncResponse
from app.config import get_settings
from app.db.session import get_session
from app.leaderboard.service import LeaderboardService
from app.learning.clock import Clock

router = APIRouter(prefix="/leaderboard", tags=["leaderboard"])


@router.post("/sync", response_model=LeaderboardSyncResponse)
def sync_score(
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> LeaderboardSyncResponse:
    settings = get_settings()
    if not settings.leaderboard_enabled:
        return LeaderboardSyncResponse(ok=False, detail="Leaderboard is not configured.")

    report = MetricsService(session, clock=clock).report()
    service = LeaderboardService(
        base_url=settings.leaderboard_url,
        timeout=settings.leaderboard_timeout_seconds,
    )
    result = service.sync(report=report, username=settings.username)
    return LeaderboardSyncResponse(ok=result.ok, detail=result.detail)
