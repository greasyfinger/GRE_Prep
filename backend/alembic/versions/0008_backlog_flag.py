"""add in_backlog flag to scheduler_states

Adds ``scheduler_states.in_backlog``: True when a learner has manually moved an
introduced word into the Backlog section.  This is the ONE stored boolean that
is not purely derived from FSRS state (AGENTS.md intentional deviation for a
manual-only marker).  The word's FSRS schedule is preserved intact; only the
review queue excludes backlogged words so they never surface in Review until the
learner explicitly returns them to Learned.

Revision ID: 0008_backlog_flag
Revises: 0007_understanding_skipped
Create Date: 2026-08-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_backlog_flag"
down_revision: str | None = "0007_understanding_skipped"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scheduler_states",
        sa.Column("in_backlog", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("scheduler_states", "in_backlog")
