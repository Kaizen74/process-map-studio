"""A role list per unit (2026-12-01, R1d of DECISIONS 116; DECISIONS 121).

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-01

Additive only (PRD constraint 16): upgrade() adds two columns and one table; downgrade() removes
only them.
- roles.family_ref: the Org Modeling role family the lane is (RF-03), the same in every unit.
- engagements.lanes_from_list: when true, a draft never makes a lane from a phrase; a step naming
  a role that isn't on the list waits for Eric to map the phrase once.
- role_phrases: each such phrase (normalised once per engagement), the role Eric mapped it to or
  that he dismissed it, and the steps of the latest draft still waiting for it.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

ID = sa.String(length=36)


def upgrade() -> None:
    with op.batch_alter_table("roles") as batch:
        batch.add_column(sa.Column("family_ref", sa.String(length=16), nullable=True))
    with op.batch_alter_table("engagements") as batch:
        batch.add_column(sa.Column("lanes_from_list", sa.Boolean(), nullable=False,
                                   server_default=sa.false()))  # fmt: skip
    op.create_table(
        "role_phrases",
        sa.Column("id", ID, primary_key=True),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("engagement_id", ID, sa.ForeignKey("engagements.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("phrase", sa.Text(), nullable=False),
        sa.Column("phrase_key", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("role_id", ID, sa.ForeignKey("roles.id", ondelete="SET NULL"), nullable=True,
                  index=True),
        sa.Column("version_id", ID, nullable=True),
        sa.Column("step_keys", sa.JSON(), nullable=False),
        sa.UniqueConstraint("engagement_id", "phrase_key", name="uq_role_phrases_key"),
    )  # fmt: skip


def downgrade() -> None:
    op.drop_table("role_phrases")
    with op.batch_alter_table("engagements") as batch:
        batch.drop_column("lanes_from_list")
    with op.batch_alter_table("roles") as batch:
        batch.drop_column("family_ref")
