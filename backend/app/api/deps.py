"""Shared FastAPI dependencies for API routes."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from fastapi import Depends
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.session import get_session
from app.learning.clock import Clock, FixedClock, SystemClock

if TYPE_CHECKING:
    from app.tutor.judge_service import JudgeService
    from app.tutor.service import TutorService

# Process-wide clock. In production this is the SystemClock. In tests it can be
# swapped for a FixedClock, either via FastAPI dependency_overrides (unit/API
# tests) or via the test-clock router when GRE_ENABLE_TEST_CLOCK is on (E2E).
_clock: Clock = SystemClock()


def get_clock() -> Clock:
    return _clock


def set_test_clock(instant: dt.datetime) -> FixedClock:
    """Replace the process clock with a FixedClock at ``instant`` (test-only)."""
    global _clock
    clock = FixedClock(instant)
    _clock = clock
    return clock


def reset_clock() -> None:
    global _clock
    _clock = SystemClock()


def get_tutor_service(
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TutorService:
    """Build a TutorService for a request.

    When no tutor server URL is configured, the model is ``None`` and the
    service returns graceful "unavailable" results — the core study API stays
    fully usable regardless.
    """
    from app.tutor.llm import LlmClient, build_chat_client
    from app.tutor.service import TutorService

    client: LlmClient | None = build_chat_client(
        base_url=settings.tutor_base_url,
        model_name=settings.tutor_model_name,
    )
    return TutorService(
        session,
        client=client,
        model_name=settings.tutor_model_name,
        model_revision=settings.tutor_model_revision,
        quantization=settings.tutor_quantization,
        timeout_seconds=settings.tutor_timeout_seconds,
    )


def get_judge_service(
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> JudgeService:
    """Build a JudgeService for a request.

    When no tutor server URL is configured, the client is ``None`` and the judge
    records every attempt as *ungraded* (no schedule change) — the core study
    flow stays usable with the model unavailable.
    """
    from app.tutor.judge_service import JudgeService
    from app.tutor.llm import LlmClient, build_chat_client

    # E2E: a deterministic keyword-matching judge, no model/network (gated).
    if settings.enable_test_judge:
        from app.tutor.e2e_judge import TestJudge

        return TestJudge(session)  # type: ignore[return-value]

    client: LlmClient | None = build_chat_client(
        base_url=settings.tutor_base_url,
        model_name=settings.tutor_model_name,
    )
    return JudgeService(
        session,
        client=client,
        model_name=settings.tutor_model_name,
        model_revision=settings.tutor_model_revision,
        quantization=settings.tutor_quantization,
        timeout_seconds=settings.tutor_timeout_seconds,
    )
