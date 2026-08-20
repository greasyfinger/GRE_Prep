"""Test-only support router (clock control + learner-state reset).

Mounted ONLY when ``GRE_ENABLE_TEST_CLOCK`` is true (E2E runs). It lets a
browser test control the server clock so a reviewed card becomes due
deterministically, and reset learner state (scheduler states, reviews,
sessions, notes) between tests without re-importing the catalog. It never
mutates the catalog itself and is never mounted in production.
"""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.deps import get_clock, reset_clock, set_test_clock
from app.db.session import get_session
from app.learning.models import Note, ReviewEvent, SchedulerState, StudySession

router = APIRouter(prefix="/testsupport", tags=["test"])


class SetClockRequest(BaseModel):
    instant: dt.datetime


class AdvanceRequest(BaseModel):
    seconds: int


class ClockOut(BaseModel):
    now: dt.datetime


@router.post("/clock/set", response_model=ClockOut)
def set_clock(body: SetClockRequest) -> ClockOut:
    clock = set_test_clock(body.instant)
    return ClockOut(now=clock.now())


@router.post("/clock/advance", response_model=ClockOut)
def advance_clock(body: AdvanceRequest) -> ClockOut:
    current = get_clock().now()
    clock = set_test_clock(current + dt.timedelta(seconds=body.seconds))
    return ClockOut(now=clock.now())


@router.post("/clock/reset", response_model=ClockOut)
def reset() -> ClockOut:
    reset_clock()
    return ClockOut(now=get_clock().now())


@router.post("/reset-progress", status_code=204)
def reset_progress(session: Session = Depends(get_session)) -> None:
    """Delete all learner state (append-only reviews, states, sessions, notes).

    Test-only convenience so each browser test starts from a clean progress
    slate against the same seeded catalog.
    """
    session.execute(delete(ReviewEvent))
    session.execute(delete(Note))
    session.execute(delete(SchedulerState))
    session.execute(delete(StudySession))
