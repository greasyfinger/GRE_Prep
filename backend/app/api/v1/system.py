"""System endpoints: health, readiness, and version.

- ``/health`` is a liveness probe: the process is up. It never touches the DB.
- ``/ready`` is a readiness probe: dependencies (the database) are reachable.
- ``/version`` reports the build/runtime version metadata.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.api.errors import ProblemException
from app.config import Settings, get_settings
from app.db.session import get_session

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: str


class ReadinessResponse(BaseModel):
    status: str
    database: str


class VersionResponse(BaseModel):
    name: str
    version: str
    environment: str


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadinessResponse, summary="Readiness probe")
def ready(session: Session = Depends(get_session)) -> ReadinessResponse:
    """Report whether dependencies (the database) are reachable.

    On a database failure this returns a structured ``503`` problem response
    (``database`` unreachable) rather than letting the error surface as an
    unhandled ``500`` — a readiness probe must fail cleanly and on-contract.
    """
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise ProblemException(
            status_code=503,
            title="Service unavailable",
            detail="Database is not reachable.",
            type_="not-ready",
        ) from exc
    return ReadinessResponse(status="ready", database="ok")


@router.get("/version", response_model=VersionResponse, summary="Version metadata")
def version(settings: Settings = Depends(get_settings)) -> VersionResponse:
    return VersionResponse(
        name="gre-prep-backend",
        version=__version__,
        environment=settings.env,
    )
