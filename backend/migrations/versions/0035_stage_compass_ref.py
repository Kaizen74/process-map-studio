"""A stage keeps the Capability Compass reference it came from (2026-12-03; DECISIONS 131).

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-03

Additive only (PRD constraint 16): upgrade() adds one column; downgrade() removes only it.
- value_stream_stages.compass_ref: the Compass's stage reference (`ST-1`, CC1) when the stage came
  from the hand-off packet; null for a stage typed on Setup.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("value_stream_stages") as batch:
        batch.add_column(sa.Column("compass_ref", sa.String(length=16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("value_stream_stages") as batch:
        batch.drop_column("compass_ref")
