"""A draft that stops part-way keeps what it has read (2026-12-02, R2e of DECISIONS 122;
DECISIONS 127).

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-02

Additive only (PRD constraint 16): upgrade() adds two columns; downgrade() removes only them.
- map_versions.done_units: the parts of the draft run that finished (each source read, each
  stage), so Try again carries on after them; null once the draft is finished.
- map_versions.stopped_stage: the stage the draft stopped at (state `stopped`), else null.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("map_versions") as batch:
        batch.add_column(sa.Column("done_units", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("stopped_stage", sa.String(length=16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("map_versions") as batch:
        batch.drop_column("stopped_stage")
        batch.drop_column("done_units")
