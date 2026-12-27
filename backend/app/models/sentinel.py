"""SENTINEL models: SecurityEvent, DetectionRule, Incident."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class DetectionRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "detection_rules"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    rule_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # threshold | pattern | anomaly | composite
    conditions: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    severity: Mapped[str] = mapped_column(String(50), default="medium", nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class SecurityEvent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "security_events"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    application_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    source_ip: Mapped[str | None] = mapped_column(String(45), nullable=True, index=True)
    destination: Mapped[str | None] = mapped_column(String(255), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    severity: Mapped[str] = mapped_column(String(50), default="info", nullable=False, index=True)
    # info | low | medium | high | critical
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    detection_rule_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    matched_rules: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    request_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    evidence_references: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="new", nullable=False, index=True)
    # new | processing | investigated | closed | false_positive
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    raw_payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    __table_args__ = (
        Index("ix_security_events_org_type", "organisation_id", "event_type"),
        Index("ix_security_events_org_severity", "organisation_id", "severity"),
    )


class Incident(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "incidents"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    application_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), default="open", nullable=False, index=True)
    # open | investigating | contained | resolved | closed | false_positive
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    source_event_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    source_ips: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    indicators: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    investigation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(36), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_incidents_org_status", "organisation_id", "status"),
    )
