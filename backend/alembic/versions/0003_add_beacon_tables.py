"""add beacon_clients and beacon_hits tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-27

Adds passive HTTP collection beacon infrastructure to CYBER DETECTIVE.
Beacons are 1×1 pixels, JS snippets, or custom developer payloads embedded
in decoy content. All collection is passive — only what an inbound HTTP
request naturally contains.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB = postgresql.JSONB


def upgrade() -> None:
    op.create_table(
        "beacon_clients",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organisation_id", sa.String(36), nullable=False),
        sa.Column("investigation_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("beacon_token", sa.String(64), nullable=False, unique=True),
        sa.Column("beacon_type", sa.String(50), nullable=False, server_default="pixel"),
        sa.Column("custom_payload_path", sa.Text()),
        sa.Column("custom_payload_filename", sa.String(500)),
        sa.Column("custom_payload_mime", sa.String(255)),
        sa.Column("allowed_fields", JSONB(), nullable=False, server_default="[]"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_hit_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("consent_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consent_notes", sa.Text()),
        sa.Column("test_environment_id", sa.String(255)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_beacon_clients_token", "beacon_clients", ["beacon_token"])
    op.create_index("ix_beacon_clients_org_inv", "beacon_clients",
                    ["organisation_id", "investigation_id"])

    op.create_table(
        "beacon_hits",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("beacon_client_id", sa.String(36), nullable=False),
        sa.Column("investigation_id", sa.String(36), nullable=False),
        sa.Column("organisation_id", sa.String(36), nullable=False),
        sa.Column("observed_source_ip", sa.String(45)),
        sa.Column("observed_source_port", sa.Integer()),
        sa.Column("user_agent", sa.Text()),
        sa.Column("referer", sa.Text()),
        sa.Column("accept_language", sa.String(255)),
        sa.Column("accept_encoding", sa.String(255)),
        sa.Column("dnt", sa.String(10)),
        sa.Column("request_headers", JSONB(), nullable=False, server_default="{}"),
        sa.Column("browser_fingerprint", JSONB(), nullable=False, server_default="{}"),
        sa.Column("timing", JSONB(), nullable=False, server_default="{}"),
        sa.Column("evidence_id", sa.String(36)),
        sa.Column("is_authenticated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_beacon_hits_client", "beacon_hits", ["beacon_client_id"])
    op.create_index("ix_beacon_hits_investigation", "beacon_hits", ["investigation_id"])
    op.create_index("ix_beacon_hits_received_at", "beacon_hits", ["received_at"])


def downgrade() -> None:
    op.drop_table("beacon_hits")
    op.drop_table("beacon_clients")
