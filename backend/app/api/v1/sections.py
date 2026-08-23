"""Sections API: backlog move endpoint + section list/count endpoints.

Routes
------
POST /study/backlog
    Move an introduced word to/from the Backlog section.
    Body: {word_id: int, direction: "to_backlog"|"to_learned"}
    Returns: BacklogMoveResponse (direction, section, scheduler_state)

GET /study/sections
    Aggregate counts for all three sections (to_learn / learned / backlog).
    Returns: SectionCountsOut

GET /study/sections/{section}
    Paginated word list for one section (supports limit/offset query params).
    Returns: SectionListOut
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_clock
from app.api.errors import ProblemException
from app.api.v1.schemas import (
    BacklogMoveRequest,
    BacklogMoveResponse,
    SchedulerStateOut,
    SectionCountsOut,
    SectionListOut,
    WordSummary,
)
from app.db.session import get_session
from app.learning.clock import Clock
from app.learning.piles import PileService, Section, SectionCounts
from app.learning.service import (
    InactiveWordError,
    StudyService,
    WordNotFoundError,
    WordNotIntroducedError,
)

router = APIRouter(prefix="/study", tags=["sections"])


@router.post(
    "/backlog",
    response_model=BacklogMoveResponse,
    summary="Move a word to/from the Backlog section",
)
def backlog_move(
    body: BacklogMoveRequest,
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> BacklogMoveResponse:
    """Move an introduced word into or out of the Backlog section.

    - ``to_backlog``: Learned → Backlog. The word leaves the review queue.
    - ``to_learned``: Backlog → Learned. The word re-enters the review queue
      on its existing FSRS schedule.

    Only words that have already been introduced (i.e. scheduler state exists
    and ``state != 'new'``) may be moved.  A never-introduced word returns 409.
    """
    service = StudyService(session, clock=clock)
    try:
        if body.direction == "to_backlog":
            result = service.move_to_backlog(word_id=body.word_id)
            current_section = "backlog"
        else:
            result = service.return_to_learned(word_id=body.word_id)
            current_section = "learned"
    except WordNotFoundError as exc:
        raise ProblemException(status_code=404, title="Not found", detail=str(exc)) from exc
    except InactiveWordError as exc:
        raise ProblemException(
            status_code=409, title="Conflict", detail=str(exc), type_="inactive-word"
        ) from exc
    except WordNotIntroducedError as exc:
        raise ProblemException(
            status_code=409,
            title="Conflict",
            detail=str(exc),
            type_="word-not-introduced",
        ) from exc

    return BacklogMoveResponse(
        direction=result.direction,
        section=current_section,
        scheduler_state=SchedulerStateOut.model_validate(result.state),
    )


@router.get(
    "/sections",
    response_model=SectionCountsOut,
    summary="Section counts (To Learn / Learned / Backlog)",
)
def section_counts(
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> SectionCountsOut:
    """Return exact counts for all three user-facing sections.

    Counts are computed independently of any display limit so truncating a
    list can never hide the true size of a section.
    """
    counts: SectionCounts = PileService(session, clock=clock).section_counts()
    return SectionCountsOut(
        to_learn=counts.to_learn,
        learned=counts.learned,
        backlog=counts.backlog,
        total=counts.total,
    )


@router.get(
    "/sections/{section}",
    response_model=SectionListOut,
    summary="Paginated word list for one section",
)
def section_list(
    section: Section,
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> SectionListOut:
    """Return words in the given section, paginated.

    ``section`` must be one of ``to_learn``, ``learned``, or ``backlog``.
    An unknown value returns 422 (FastAPI enum validation).

    ``total`` reflects the full section count, independent of ``limit``.
    """
    service = PileService(session, clock=clock)
    counts = service.section_counts()
    total = {
        Section.to_learn: counts.to_learn,
        Section.learned: counts.learned,
        Section.backlog: counts.backlog,
    }[section]
    words = service.list_section(section, limit=limit, offset=offset)
    return SectionListOut(
        section=section,
        total=total,
        items=[WordSummary.model_validate(w) for w in words],
    )
