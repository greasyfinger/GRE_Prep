"""Aggregate router for API version 1."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import analytics, catalog, games, leaderboard, sections, study, system, tutor

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(system.router)
api_v1.include_router(catalog.router)
api_v1.include_router(study.router)
api_v1.include_router(sections.router)
api_v1.include_router(analytics.router)
api_v1.include_router(leaderboard.router)
api_v1.include_router(tutor.router)
api_v1.include_router(games.router)
