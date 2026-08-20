"""enrichment pronunciations

Adds the ``pronunciations`` table (sourced IPA/audio with provenance) populated
by M2 enrichment. Etymology and lexical-relation tables already exist from the
catalog/provenance migration (0002).

Revision ID: 0004_enrichment_pronunciations
Revises: 0003_learner_and_review_state
Create Date: 2026-08-20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_enrichment_pronunciations"
down_revision: str | None = "0003_learner_and_review_state"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pronunciations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("word_id", sa.Integer(), nullable=False),
        sa.Column("import_id", sa.Integer(), nullable=True),
        sa.Column("ipa", sa.String(length=200), nullable=True),
        sa.Column("audio_url", sa.String(length=1000), nullable=True),
        sa.Column("tags", sa.Text(), nullable=True),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("source_version", sa.String(length=100), nullable=False),
        sa.Column("canonical_url", sa.String(length=1000), nullable=False),
        sa.Column("license", sa.String(length=100), nullable=False),
        sa.Column("license_url", sa.String(length=1000), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_revision", sa.String(length=200), nullable=True),
        sa.Column("content_hash", sa.String(length=128), nullable=False),
        sa.Column("normalizer_version", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["import_id"], ["catalog_imports.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["word_id"], ["words.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("word_id", "ipa", "audio_url", name="uq_pronunciation_unique"),
    )
    with op.batch_alter_table("pronunciations", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_pronunciations_word_id"), ["word_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("pronunciations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_pronunciations_word_id"))
    op.drop_table("pronunciations")
