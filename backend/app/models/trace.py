"""TRACE models: ThreatIndicator, IndicatorEnrichment."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ThreatIndicator(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "threat_indicators"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    indicator_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # ip | domain | url | hash | email | asn
    value: Mapped[str] = mapped_column(String(1000), nullable=False, index=True)
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    observation_count: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False
    )
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tags: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    source_investigation_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    source_incident_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    is_enriched: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enrichment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    __table_args__ = (
        Index("ix_threat_indicators_type_value", "indicator_type", "value"),
        Index("ix_threat_indicators_org_type", "organisation_id", "indicator_type"),
    )


class IndicatorEnrichment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "indicator_enrichments"

    indicator_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    # ipapi | maxmind | shodan | virustotal | internal | unavailable
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    unavailability_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # IP-specific enrichment
    asn: Mapped[str | None] = mapped_column(String(50), nullable=True)
    asn_org: Mapped[str | None] = mapped_column(String(255), nullable=True)
    network_provider: Mapped[str | None] = mapped_column(String(255), nullable=True)
    country_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    country_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    region: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_vpn: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_proxy: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_tor: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_datacenter: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    # Domain enrichment
    registrar: Mapped[str | None] = mapped_column(String(255), nullable=True)
    registration_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dns_records: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    whois_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Reputation
    reputation_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    reputation_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    known_malicious: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    raw_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
