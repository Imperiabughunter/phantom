"""rename metadata -> extra_metadata on affected tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-27

Renames the `metadata` column to `extra_metadata` on the five tables where
the name conflicted with SQLAlchemy's reserved DeclarativeBase.metadata attribute:

  - decoy_sessions
  - submitted_files
  - investigation_relationships
  - evidence
  - evidence_access_records
  - approval_records
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RENAMES = [
    ("decoy_sessions",             "metadata", "extra_metadata"),
    ("submitted_files",            "metadata", "extra_metadata"),
    ("investigation_relationships","metadata", "extra_metadata"),
    ("evidence",                   "metadata", "extra_metadata"),
    ("evidence_access_records",    "metadata", "extra_metadata"),
    ("approval_records",           "metadata", "extra_metadata"),
]


def upgrade() -> None:
    # 0001 now creates extra_metadata directly, so only databases from before that need the rename.
    inspector = sa.inspect(op.get_bind())
    for table, old_col, new_col in RENAMES:
        if old_col in {c["name"] for c in inspector.get_columns(table)}:
            op.alter_column(table, old_col, new_column_name=new_col)


def downgrade() -> None:
    for table, old_col, new_col in RENAMES:
        op.alter_column(table, new_col, new_column_name=old_col)
