"""Add the decision-model catalog.

Revision ID: p1q2r3s4t5u6
Revises: o0p1q2r3s4t5
Create Date: 2026-12-04

bud-runtime spec 031 DM5 (FRD D-50..D-53, CONTRACTS C11): one row per Hugging Face repository that
Bud-Decision-Runtime serves, seeded from the runtime's pinned ``models.json``. budmodel looks a repository up
here when a model is added; a hit records it as a decision model with its family and ``decision_options``.

A new table only, so the previous image keeps running against it.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op


revision: str = "p1q2r3s4t5u6"
down_revision: Union[str, None] = "o0p1q2r3s4t5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the table."""
    op.create_table(
        "decision_model",
        sa.Column("id", postgresql.UUID(), nullable=False),
        sa.Column("repo", sa.String(), nullable=False),
        sa.Column("repo_key", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("revision", sa.String(), nullable=True),
        sa.Column("decision_family", sa.String(), nullable=False),
        sa.Column("keeps_state", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("runtime_version", sa.String(), nullable=False),
        sa.Column("licence", sa.String(), nullable=True),
        sa.Column("decision_options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("modified_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_decision_model_repo_key", "decision_model", ["repo_key"], unique=True)
    op.create_index("ix_decision_model_decision_family", "decision_model", ["decision_family"])


def downgrade() -> None:
    """Drop the table."""
    op.drop_index("ix_decision_model_decision_family", table_name="decision_model")
    op.drop_index("ix_decision_model_repo_key", table_name="decision_model")
    op.drop_table("decision_model")
