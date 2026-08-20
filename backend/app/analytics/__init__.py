"""Analytics domain: study-plan drift, progress, confidence, and retention.

Everything here is *derived* from the scheduler state and the append-only review
history. Analytics never mutates learner progress and is never the scheduler's
source of truth (``AGENTS.md`` invariants): confidence in particular is a
read-only summary, not a scheduling input.

Calendar-facing computations (study-day counting, "today", drift) use the
learner's configured timezone; all stored instants remain UTC.
"""

from __future__ import annotations
