"""append-only understanding attempts (M4-003)

Adds the ``understanding_attempts`` table: the persisted, attributable record of
each judge-graded understanding attempt. The judge grade (and any human override)
that drives FSRS lives here, with full judge provenance and a link to the review
event it produced. Append-only; a catalog reimport never touches it.

Revision ID: 0006_understanding_attempts
Revises: 0005_study_plan_fields
Create Date: 2026-08-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006_understanding_attempts"
down_revision: str | None = "0005_study_plan_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "understanding_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("word_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.Column("review_event_id", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("understanding_text", sa.Text(), nullable=False),
        sa.Column("judge_grade", sa.Integer(), nullable=True),
        sa.Column("human_override_grade", sa.Integer(), nullable=True),
        sa.Column("correction", sa.Text(), nullable=False, server_default=""),
        sa.Column("matched_points", sa.Text(), nullable=True),
        sa.Column("missed_points", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("graded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("judge_model", sa.String(length=200), nullable=True),
        sa.Column("judge_prompt_version", sa.String(length=50), nullable=True),
        sa.Column("judge_schema_version", sa.String(length=50), nullable=True),
        sa.Column("judge_rubric_version", sa.String(length=50), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["word_id"], ["words.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["study_sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["review_event_id"], ["review_events.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "judge_grade IS NULL OR (judge_grade >= 1 AND judge_grade <= 4)",
            name="ck_understanding_judge_grade_range",
        ),
        sa.CheckConstraint(
            "human_override_grade IS NULL OR "
            "(human_override_grade >= 1 AND human_override_grade <= 4)",
            name="ck_understanding_override_grade_range",
        ),
        sa.UniqueConstraint("idempotency_key", name="uq_understanding_idempotency_key"),
    )
    op.create_index("ix_understanding_attempts_word_id", "understanding_attempts", ["word_id"])


def downgrade() -> None:
    op.drop_index("ix_understanding_attempts_word_id", table_name="understanding_attempts")
    op.drop_table("understanding_attempts")
