"""Shared FastAPI dependencies for API routes."""

from __future__ import annotations

import datetime as dt

from app.learning.clock import Clock, FixedClock, SystemClock

# Process-wide clock. In production this is the SystemClock. In tests it can be
# swapped for a FixedClock, either via FastAPI dependency_overrides (unit/API
# tests) or via the test-clock router when GRE_ENABLE_TEST_CLOCK is on (E2E).
_clock: Clock = SystemClock()


def get_clock() -> Clock:
    return _clock


def set_test_clock(instant: dt.datetime) -> FixedClock:
    """Replace the process clock with a FixedClock at ``instant`` (test-only)."""
    global _clock
    clock = FixedClock(instant)
    _clock = clock
    return clock


def reset_clock() -> None:
    global _clock
    _clock = SystemClock()
