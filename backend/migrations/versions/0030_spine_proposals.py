"""Claude's proposals of a stage's common steps (2026-12-01, R1c of DECISIONS 116; DECISIONS 120).

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-01

Additive only (PRD constraint 16): upgrade() adds one table; downgrade() removes only it.
- spine_proposals: one row per finished proposal job for a stage: the checked steps with their
  quotes, the checklist, the documents read, the model and instruction version (the run record),
  how many steps were left out, and the step numbers Eric has used.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

ID = sa.String(length=36)


def upgrade() -> None:
    op.create_table(
        "spine_proposals",
        sa.Column("id", ID, primary_key=True),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("stage_id", ID, sa.ForeignKey("value_stream_stages.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("job_id", ID, nullable=False),
        sa.Column("model", sa.Text(), nullable=False, server_default=""),
        sa.Column("instructions", sa.Text(), nullable=False, server_default=""),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("used", sa.JSON(), nullable=False),
    )  # fmt: skip


def downgrade() -> None:
    op.drop_table("spine_proposals")
