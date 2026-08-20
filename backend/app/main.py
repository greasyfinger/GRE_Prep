"""FastAPI application factory.

Business rules live in services/domain functions; this module only wires the
HTTP surface: settings, CORS, error contract, and routers.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.errors import install_error_handlers
from app.api.v1.router import api_v1
from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure a FastAPI application instance."""
    settings = settings or get_settings()

    app = FastAPI(
        title="GRE Prep API",
        version=__version__,
        description="Local-first GRE vocabulary tutor backend.",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    install_error_handlers(app)
    app.include_router(api_v1)

    # Test-only support (clock + progress reset), mounted solely for E2E runs.
    if settings.enable_test_clock:
        from app.api.v1.testsupport import router as testsupport_router

        app.include_router(testsupport_router, prefix="/api/v1")

    return app


# Module-level app for `uvicorn app.main:app`.
app = create_app()
