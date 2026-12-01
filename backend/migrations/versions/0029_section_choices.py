"""What to read in a document (2026-12-01, R1b of DECISIONS 116; DECISIONS 119).

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-01

Additive only (PRD constraint 16): upgrade() adds one table and one column; downgrade() removes
only them.
- section_choices: Eric's choice per top-level section of a document (include, reference or out)
  and the stage a read section belongs to. No row for a source = the whole document is read.
- sources.diagram_pages: the PDF pages read box by box as a process-flow diagram, so the outline
  can flag a section holding a flowchart.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

ID = sa.String(length=36)


def upgrade() -> None:
    op.create_table(
        "section_choices",
        sa.Column("id", ID, primary_key=True),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("source_id", ID, sa.ForeignKey("sources.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("section_key", sa.Text(), nullable=False),
        sa.Column("use", sa.String(length=16), nullable=False),
        sa.Column("stage_id", ID, sa.ForeignKey("value_stream_stages.id", ondelete="SET NULL"),
                  nullable=True, index=True),
        sa.UniqueConstraint("source_id", "section_key", name="uq_section_choices_source_key"),
    )  # fmt: skip
    with op.batch_alter_table("sources") as batch:
        batch.add_column(sa.Column("diagram_pages", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("sources") as batch:
        batch.drop_column("diagram_pages")
    op.drop_table("section_choices")
