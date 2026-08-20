"""Problem-details-style structured error contract.

All API errors serialize to a stable JSON shape so the frontend and contract
tests can rely on it (``docs/ARCHITECTURE.md`` -> API conventions).
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_CONTENT_TYPE = "application/problem+json"

# HTTP status codes used by the error contract. Defined locally to avoid the
# deprecated Starlette status-name aliases.
HTTP_400_BAD_REQUEST = 400
HTTP_404_NOT_FOUND = 404
HTTP_409_CONFLICT = 409
HTTP_422_UNPROCESSABLE = 422


class Problem(BaseModel):
    """RFC-9457-style problem details."""

    type: str = Field(default="about:blank", description="Problem type URI/slug.")
    title: str = Field(description="Short, human-readable summary.")
    status: int = Field(description="HTTP status code.")
    detail: str | None = Field(default=None, description="Explanation for this occurrence.")
    errors: list[dict[str, Any]] | None = Field(
        default=None, description="Field-level validation errors, if any."
    )


class ProblemException(Exception):
    """Raise to emit a structured problem response from anywhere in the app."""

    def __init__(
        self,
        *,
        status_code: int,
        title: str,
        detail: str | None = None,
        type_: str = "about:blank",
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.problem = Problem(
            type=type_, title=title, status=status_code, detail=detail, errors=errors
        )
        super().__init__(detail or title)


def _response(problem: Problem) -> JSONResponse:
    return JSONResponse(
        status_code=problem.status,
        content=jsonable_encoder(problem, exclude_none=True),
        media_type=PROBLEM_CONTENT_TYPE,
    )


def install_error_handlers(app: FastAPI) -> None:
    """Register handlers that convert exceptions to the problem contract."""

    @app.exception_handler(ProblemException)
    async def _handle_problem(_request: Request, exc: ProblemException) -> JSONResponse:
        return _response(exc.problem)

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else None
        problem = Problem(
            title=_title_for(exc.status_code),
            status=exc.status_code,
            detail=detail,
        )
        return _response(problem)

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        problem = Problem(
            type="validation-error",
            title="Request validation failed",
            status=HTTP_422_UNPROCESSABLE,
            detail="One or more request parameters were invalid.",
            errors=jsonable_encoder(exc.errors()),
        )
        return _response(problem)


def _title_for(status_code: int) -> str:
    return {
        HTTP_400_BAD_REQUEST: "Bad request",
        HTTP_404_NOT_FOUND: "Not found",
        HTTP_409_CONFLICT: "Conflict",
        HTTP_422_UNPROCESSABLE: "Unprocessable entity",
    }.get(status_code, "Error")
