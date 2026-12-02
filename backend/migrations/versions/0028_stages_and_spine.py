"""Stages of a value stream and their common steps (2026-12-01, Eric; DECISIONS 116, 118).

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-01

Additive only (PRD constraint 16): upgrade() adds two tables; downgrade() removes only them.
- value_stream_stages: an engagement's stages (L2), in order, with what starts and ends each;
  locked_at is set once the stage's common steps are agreed (never cleared).
- spine_steps: each stage's common steps (L3), in order; code (S-nn) is given at the lock from
  the engagement's code register; local_to names the one unit a step belongs to ("" = every unit).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

ID = sa.String(length=36)


def upgrade() -> None:
    op.create_table(
        "value_stream_stages",
        sa.Column("id", ID, primary_key=True),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("engagement_id", ID, sa.ForeignKey("engagements.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("starts_when", sa.Text(), nullable=False, server_default=""),
        sa.Column("ends_when", sa.Text(), nullable=False, server_default=""),
        sa.Column("locked_at", sa.String(length=32), nullable=True),
    )  # fmt: skip
    op.create_table(
        "spine_steps",
        sa.Column("id", ID, primary_key=True),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("stage_id", ID, sa.ForeignKey("value_stream_stages.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("milestone", sa.Text(), nullable=False, server_default=""),
        sa.Column("local_to", sa.Text(), nullable=False, server_default=""),
        sa.Column("code", sa.String(length=16), nullable=True),
    )  # fmt: skip


def downgrade() -> None:
    op.drop_table("spine_steps")
    op.drop_table("value_stream_stages")
