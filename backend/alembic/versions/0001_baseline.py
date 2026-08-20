"""Baseline migration.

Establishes the Alembic version history on a fresh database. Domain tables are
introduced by later migrations (P2-001 onward). Keeping an explicit baseline
means ``alembic upgrade head`` succeeds on a clean checkout before any models
exist and gives every later migration a stable ancestor.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-01-01 00:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
