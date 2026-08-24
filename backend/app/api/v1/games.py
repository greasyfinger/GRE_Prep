"""Practice Games API endpoints.

All three endpoints are read-only: no learner state is ever written here.

Routes:
  GET /study/games/options   — eligible groups per type
  GET /study/games/quiz      — build a quiz round
  GET /study/games/matching  — build a matching round
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_clock
from app.api.errors import ProblemException
from app.api.v1.schemas import (
    GameGroupOption,
    GameOptionsOut,
    GameType,
    MatchingPairOut,
    MatchingRoundOut,
    QuizQuestionOut,
    QuizRoundOut,
)
from app.db.session import get_session
from app.games.service import GameService
from app.learning.clock import Clock

router = APIRouter(prefix="/study/games", tags=["games"])


def _parse_groups(groups: str | None) -> list[int] | None:
    """Parse comma-separated group numbers; return None for empty/omitted."""
    if not groups or not groups.strip():
        return None
    parts = [p.strip() for p in groups.split(",") if p.strip()]
    if not parts:
        return None
    try:
        return [int(p) for p in parts]
    except ValueError as exc:
        raise ProblemException(
            status_code=422,
            title="Unprocessable entity",
            detail=f"groups must be comma-separated integers: {exc}",
            type_="invalid-groups",
        ) from exc


def _validate_type(type_: str) -> str:
    """Validate and normalise the type query parameter."""
    try:
        return GameType(type_).value
    except ValueError:
        raise ProblemException(
            status_code=422,
            title="Unprocessable entity",
            detail=f"type must be one of: definition, synonym, both — got {type_!r}",
            type_="invalid-game-type",
        ) from None


@router.get("/options", response_model=GameOptionsOut, summary="Eligible groups for a game type")
def game_options(
    type: str = Query(description="Game type: definition | synonym | both"),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> GameOptionsOut:
    """Return per-group eligible learned-word counts for the given type."""
    type_ = _validate_type(type)
    svc = GameService(session, clock)
    options = svc.eligible_options(type_=type_)
    return GameOptionsOut(
        groups=[
            GameGroupOption(
                group_number=g.group_number,
                definition_count=g.definition_count,
                synonym_count=g.synonym_count,
                eligible_count=g.eligible_count,
            )
            for g in options.groups
        ],
        total_eligible=options.total_eligible,
    )


@router.get("/quiz", response_model=QuizRoundOut, summary="Build a quiz round")
def game_quiz(
    type: str = Query(description="Game type: definition | synonym | both"),
    groups: str | None = Query(default=None, description="Comma-separated group numbers"),
    count: int = Query(default=10, ge=1, le=50, description="Maximum number of questions"),
    seed: int | None = Query(default=None, description="RNG seed for reproducibility"),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> QuizRoundOut:
    """Build a deterministic multiple-choice quiz round."""
    import random as _rnd

    type_ = _validate_type(type)
    group_list = _parse_groups(groups)
    actual_seed = seed if seed is not None else _rnd.randrange(2**32)

    svc = GameService(session, clock)
    round_ = svc.build_quiz(type_=type_, groups=group_list, count=count, seed=actual_seed)
    return QuizRoundOut(
        questions=[
            QuizQuestionOut(
                word=q.word,
                slug=q.slug,
                kind=q.kind,
                prompt=q.prompt,
                options=q.options,
                answer_index=q.answer_index,
                group_number=q.group_number,
            )
            for q in round_.questions
        ],
        not_enough=round_.not_enough,
        needed=round_.needed,
        available=round_.available,
    )


@router.get("/matching", response_model=MatchingRoundOut, summary="Build a matching round")
def game_matching(
    type: str = Query(description="Game type: definition | synonym | both"),
    groups: str | None = Query(default=None, description="Comma-separated group numbers"),
    size: int = Query(default=5, ge=1, le=20, description="Number of pairs"),
    seed: int | None = Query(default=None, description="RNG seed for reproducibility"),
    session: Session = Depends(get_session),
    clock: Clock = Depends(get_clock),
) -> MatchingRoundOut:
    """Build a deterministic matching game round."""
    import random as _rnd

    type_ = _validate_type(type)
    group_list = _parse_groups(groups)
    actual_seed = seed if seed is not None else _rnd.randrange(2**32)

    svc = GameService(session, clock)
    round_ = svc.build_matching(type_=type_, groups=group_list, size=size, seed=actual_seed)
    return MatchingRoundOut(
        pairs=[
            MatchingPairOut(
                word=p.word,
                slug=p.slug,
                kind=p.kind,
                match_text=p.match_text,
                group_number=p.group_number,
            )
            for p in round_.pairs
        ],
        not_enough=round_.not_enough,
        needed=round_.needed,
        available=round_.available,
    )
