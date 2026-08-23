"""add skipped flag to understanding attempts

Adds ``understanding_attempts.skipped``: True when the learner explicitly
submitted no answer during review (a self-declared blank). Such attempts apply
the lowest FSRS rating (Again) without consulting the judge, so the flag keeps
them distinguishable from a judge-graded attempt and from an ungraded one.

Revision ID: 0007_understanding_skipped
Revises: 0006_understanding_attempts
Create Date: 2026-08-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_understanding_skipped"
down_revision: str | None = "0006_understanding_attempts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "understanding_attempts",
        sa.Column("skipped", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("understanding_attempts", "skipped")
