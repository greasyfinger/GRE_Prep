"""add leaderboard identity to learner_settings

Adds two nullable columns for the opt-in shared leaderboard:

- ``leaderboard_username``: the display name the learner claims on the remote
  scoreboard (user data, editable via plan settings).
- ``leaderboard_token``: a per-learner secret that proves ownership of that
  name to the remote service. Generated once locally and never exposed by any
  API. Stored here so it survives restarts.

Both are nullable and default NULL: an existing learner simply hasn't opted in
yet, and the feature is a no-op until a username is set.

Revision ID: 0009_leaderboard_identity
Revises: 0008_backlog_flag
Create Date: 2026-08-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_leaderboard_identity"
down_revision: str | None = "0008_backlog_flag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "learner_settings",
        sa.Column("leaderboard_username", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "learner_settings",
        sa.Column("leaderboard_token", sa.String(length=128), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("learner_settings", "leaderboard_token")
    op.drop_column("learner_settings", "leaderboard_username")
