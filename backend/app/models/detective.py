"""CYBER DETECTIVE models: Investigation, InvestigationFinding, InvestigationRelationship,
CallbackClient, CallbackEvent."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class Investigation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "investigations"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    application_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="open", nullable=False, index=True)
    # open | active | pending | closed | archived
    source_indicators: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    # list of {type, value} dicts
    related_session_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    related_callback_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    network_intelligence: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    attribution_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    # 1=connection | 2=network | 3=session | 4=infrastructure | 5=corroborated
    confidence_scores: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    investigator_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_to: Mapped[str | None] = mapped_column(String(36), nullable=True)

    __table_args__ = (
        Index("ix_investigations_org_status", "organisation_id", "status"),
    )


class InvestigationFinding(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "investigation_findings"

    investigation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    finding_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # observed_fact | inference | hypothesis | unknown
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_references: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    supporting_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class InvestigationRelationship(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "investigation_relationships"

    investigation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(100), nullable=False)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)
    target_type: Mapped[str] = mapped_column(String(100), nullable=False)
    target_id: Mapped[str] = mapped_column(String(255), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # connected_to | associated_with | resolves_to | hosted_on | belongs_to
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    evidence_basis: Mapped[str | None] = mapped_column(Text, nullable=True)
    extra_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("ix_inv_rel_investigation", "investigation_id"),
    )


class CallbackClient(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "callback_clients"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    token: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Authorised test environment only - must be explicitly registered
    test_environment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    allowed_fields: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    # explicit list of fields this client is permitted to return
    max_callbacks: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    callback_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_callback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class CallbackEvent(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "callback_events"

    investigation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    client_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    token_used: Mapped[str] = mapped_column(String(128), nullable=False)
    # Observed metadata only — no assumed identity
    observed_source_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    tls_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    request_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    connection_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    test_environment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_replay: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_authenticated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evidence_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    raw_headers: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("ix_callback_events_investigation", "investigation_id"),
    )
