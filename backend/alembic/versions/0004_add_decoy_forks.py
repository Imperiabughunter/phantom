"""add decoy_forks table and template_point_id on decoy_environments

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-30

Adds:
  - decoy_forks table: per-attacker private copies forked from a Virtax point,
    with capture status and evidence linkage.
  - decoy_environments.template_point_id: the point captured once after the
    shared environment is provisioned (source for all forks).

The feature is inactive until PHANTOM_DECOY_FORK=true is set.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB = postgresql.JSONB


def upgrade() -> None:
    # Store the template point id on each environment.
    op.add_column(
        "decoy_environments",
        sa.Column("template_point_id", sa.String(255), nullable=True),
    )

    op.create_table(
        "decoy_forks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organisation_id", sa.String(36), nullable=False),
        sa.Column("environment_id", sa.String(36), nullable=False),
        sa.Column("machine_id", sa.String(255), nullable=False),
        sa.Column("template_point_id", sa.String(255), nullable=False),
        sa.Column("evidence_point_id", sa.String(255), nullable=True),
        sa.Column("evidence_id", sa.String(36), nullable=True),
        sa.Column("session_id", sa.String(36), nullable=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="ready"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("capture_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("capture_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("capture_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_decoy_forks_env_status", "decoy_forks", ["environment_id", "status"])
    op.create_index("ix_decoy_forks_org", "decoy_forks", ["organisation_id"])
    op.create_index("ix_decoy_forks_session", "decoy_forks", ["session_id"])
    op.create_index("ix_decoy_forks_evidence", "decoy_forks", ["evidence_id"])


def downgrade() -> None:
    op.drop_table("decoy_forks")
    op.drop_column("decoy_environments", "template_point_id")
