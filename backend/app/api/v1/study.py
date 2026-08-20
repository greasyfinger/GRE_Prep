"""Study API routes: queue, sessions, reveal, and idempotent review submission."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_clock
from app.api.errors import ProblemException
from app.api.v1.catalog import _word_detail
from app.api.v1.schemas import (
    QueueItemOut,
    QueueOut,
    RevealOut,
    ReviewEventOut,
    ReviewSubmitRequest,
    ReviewSubmitResponse,
    SchedulerStateOut,
    SessionCreateRequest,
    SessionOut,
)
from app.catalog.models import Word
from app.config import Settings, get_settings
from app.db.session import get_session
from app.learning.clock import Clock
from app.learning.models import StudySession
from app.learning.queue import QueueService
from app.learning.service import (
    IdempotencyConflictError,
    InactiveWordError,
    SessionNotFoundError,
    StudyService,
    WordNotFoundError,
)

router = APIRouter(prefix="/study", tags=["study"])


@router.get("/queue", response_model=QueueOut, summary="Daily study queue")
def get_queue(
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
    settings: Settings = Depends(get_settings),
) -> QueueOut:
    items = QueueService(session, clock=clock).build_queue(new_limit=settings.daily_new_limit)
    return QueueOut(
        items=[
            QueueItemOut(word_id=i.word_id, slug=i.slug, reason=i.reason, due=i.due) for i in items
        ]
    )


@router.post(
    "/sessions",
    response_model=SessionOut,
    status_code=201,
    summary="Create a study session",
)
def create_session(
    body: SessionCreateRequest,
    session: Session = Depends(get_session),
) -> SessionOut:
    study_session = StudySession(kind=body.kind)
    session.add(study_session)
    session.flush()
    return SessionOut.model_validate(study_session)


@router.get("/reveal/{slug}", response_model=RevealOut, summary="Reveal a word's answer")
def reveal(
    slug: str,
    session: Session = Depends(get_session),
) -> RevealOut:
    from sqlalchemy import select

    word = session.scalars(select(Word).where(Word.slug == slug)).one_or_none()
    if word is None:
        raise ProblemException(status_code=404, title="Not found", detail=f"No word {slug!r}")
    state = StudyService(session).get_state(word.id)
    return RevealOut(
        word=_word_detail(word),
        scheduler_state=(SchedulerStateOut.model_validate(state) if state else None),
    )


@router.post("/reviews", response_model=ReviewSubmitResponse, summary="Submit a review")
def submit_review(
    body: ReviewSubmitRequest,
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> ReviewSubmitResponse:
    service = StudyService(session, clock=clock)
    try:
        result = service.submit_review(
            word_id=body.word_id,
            rating=body.rating,
            idempotency_key=body.idempotency_key,
            mode=body.mode,
            session_id=body.session_id,
        )
    except (WordNotFoundError, SessionNotFoundError) as exc:
        raise ProblemException(status_code=404, title="Not found", detail=str(exc)) from exc
    except InactiveWordError as exc:
        raise ProblemException(
            status_code=409, title="Conflict", detail=str(exc), type_="inactive-word"
        ) from exc
    except IdempotencyConflictError as exc:
        raise ProblemException(
            status_code=409, title="Conflict", detail=str(exc), type_="idempotency-key-conflict"
        ) from exc

    return ReviewSubmitResponse(
        event=ReviewEventOut.model_validate(result.event),
        scheduler_state=SchedulerStateOut.model_validate(result.state),
        created=result.created,
    )
