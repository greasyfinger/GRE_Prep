"""Tutor API route (P4-005).

Exposes one bounded tutor action per request. The tutor is optional: when no
model is configured or it fails/times out, the endpoint returns a structured
``available: false`` result (HTTP 200) rather than an error, so the frontend can
show a fallback without the core study flow ever being blocked.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_tutor_service
from app.api.errors import ProblemException
from app.api.v1.schemas import ChatRequest, ChatResponse, TutorRequest, TutorResponseOut
from app.catalog.models import Word
from app.db.session import get_session
from app.tutor.schemas import TutorAction
from app.tutor.service import TutorService

router = APIRouter(prefix="/tutor", tags=["tutor"])


@router.post("/{slug}", response_model=TutorResponseOut, summary="Ask the tutor about a word")
def ask_tutor(
    slug: str,
    body: TutorRequest,
    session: Session = Depends(get_session),
    tutor: TutorService = Depends(get_tutor_service),
) -> TutorResponseOut:
    word = session.scalars(select(Word).where(Word.slug == slug)).one_or_none()
    if word is None:
        raise ProblemException(status_code=404, title="Not found", detail=f"No word {slug!r}")

    result = tutor.generate(
        word_id=word.id,
        action=TutorAction(body.action),
        instruction=body.instruction,
    )
    return TutorResponseOut(
        action=result.action.value,
        available=result.available,
        cached=result.cached,
        response=result.response,
        error=result.error,
    )


@router.post(
    "/{slug}/chat",
    response_model=ChatResponse,
    summary="Multi-turn grounded chat with the tutor about a word",
)
def chat_tutor(
    slug: str,
    body: ChatRequest,
    session: Session = Depends(get_session),
    tutor: TutorService = Depends(get_tutor_service),
) -> ChatResponse:
    """Send a conversation turn to the tutor and receive a grounded reply.

    The running conversation is passed as ``messages`` (newest last); history
    is capped server-side.  Returns ``available=false`` with an empty reply on
    any model failure — never blocks the study flow.
    """
    word = session.scalars(select(Word).where(Word.slug == slug)).one_or_none()
    if word is None:
        raise ProblemException(status_code=404, title="Not found", detail=f"No word {slug!r}")

    messages = [{"role": m.role, "content": m.content} for m in body.messages]
    result = tutor.chat(word_id=word.id, messages=messages)
    return ChatResponse(available=result.available, reply=result.reply)
