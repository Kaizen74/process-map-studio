"""Prompt caching recorded per AI call (2026-12-01, R2a of DECISIONS 122; DECISIONS 123).

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-01

Additive only (PRD constraint 16): upgrade() adds two columns; downgrade() removes only them.
- ai_calls.cache_read_tokens: tokens of the call's instructions read from the prompt cache.
- ai_calls.cache_write_tokens: tokens written to the prompt cache by the call.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ai_calls") as batch:
        batch.add_column(sa.Column("cache_read_tokens", sa.Integer(), nullable=False,
                                   server_default="0"))  # fmt: skip
        batch.add_column(sa.Column("cache_write_tokens", sa.Integer(), nullable=False,
                                   server_default="0"))  # fmt: skip


def downgrade() -> None:
    with op.batch_alter_table("ai_calls") as batch:
        batch.drop_column("cache_write_tokens")
        batch.drop_column("cache_read_tokens")
