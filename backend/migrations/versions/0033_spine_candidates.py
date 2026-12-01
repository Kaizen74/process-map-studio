"""Facts that fit no common step, offered to Eric (2026-12-01, R2b of DECISIONS 122; DECISIONS 124).

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-01

Additive only (PRD constraint 16): upgrade() adds one table; downgrade() removes only it.
- spine_candidates: per draft, checked claims that S2_fit matched to no common step, grouped by
  the source section they come from; Eric makes each group a new common step, detail of a step,
  or out of scope (status), never the map by itself.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

ID = sa.String(length=36)


def upgrade() -> None:
    op.create_table(
        "spine_candidates",
        sa.Column("id", ID, primary_key=True),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("version_id", ID, sa.ForeignKey("map_versions.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("source_id", ID, sa.ForeignKey("sources.id", ondelete="SET NULL"),
                  nullable=True, index=True),
        sa.Column("section", sa.Text(), nullable=False, server_default=""),
        sa.Column("claim_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("resolution", sa.Text(), nullable=False, server_default=""),
    )  # fmt: skip


def downgrade() -> None:
    op.drop_table("spine_candidates")
