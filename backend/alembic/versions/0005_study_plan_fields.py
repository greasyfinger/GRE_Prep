"""study plan fields on learner_settings

Adds the study-plan columns that drive schedule-drift analytics (P5-001):
study_days (JSON weekday set), daily_target, plan_start_date, target_date, and
target_total_words. All are nullable/optional so existing rows upgrade cleanly
and an unconfigured plan degrades to "every day, catalog-sized goal".

Revision ID: 0005_study_plan_fields
Revises: 0004_enrichment_pronunciations
Create Date: 2026-08-20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_study_plan_fields"
down_revision: str | None = "0004_enrichment_pronunciations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("learner_settings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("study_days", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("daily_target", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("plan_start_date", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("target_date", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("target_total_words", sa.Integer(), nullable=True))
        batch_op.create_check_constraint(
            "ck_daily_target_nonneg", "daily_target IS NULL OR daily_target >= 0"
        )
        batch_op.create_check_constraint(
            "ck_target_total_nonneg",
            "target_total_words IS NULL OR target_total_words >= 0",
        )


def downgrade() -> None:
    with op.batch_alter_table("learner_settings", schema=None) as batch_op:
        batch_op.drop_constraint("ck_target_total_nonneg", type_="check")
        batch_op.drop_constraint("ck_daily_target_nonneg", type_="check")
        batch_op.drop_column("target_total_words")
        batch_op.drop_column("target_date")
        batch_op.drop_column("plan_start_date")
        batch_op.drop_column("daily_target")
        batch_op.drop_column("study_days")
