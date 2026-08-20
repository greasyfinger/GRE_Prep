"""Shared FastAPI dependencies for API routes."""

from __future__ import annotations

from app.learning.clock import Clock, SystemClock

# Process-wide clock. Tests override this via dependency_overrides so scheduling
# and pile/queue queries observe a frozen instant.
_clock: Clock = SystemClock()


def get_clock() -> Clock:
    return _clock
