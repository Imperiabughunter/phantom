"""CYBER DETECTIVE models: Investigation, InvestigationFinding, InvestigationRelationship,
CallbackClient, CallbackEvent, BeaconClient, BeaconHit."""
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
    source_indicators: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    related_session_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    related_callback_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    network_intelligence: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    attribution_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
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
    test_environment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    allowed_fields: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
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


# ── Beacon collection ──────────────────────────────────────────────────────────

class BeaconClient(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    A beacon client is a tracking pixel, JS snippet, or document beacon
    embedded in decoy content. When the target fetches it, PHANTOM records
    the HTTP connection metadata they voluntarily send.

    All collection is passive — no code is pushed to the target. The beacon
    is a URL the target's device requests on its own. What PHANTOM records
    is exactly what any web server receives from a normal HTTP request.

    Requires explicit consent_confirmed=True and an authorised test environment.
    """
    __tablename__ = "beacon_clients"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Unique token embedded in the beacon URL — authentication for incoming hits
    beacon_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)

    # Beacon type controls what PHANTOM serves at the beacon URL
    # pixel   — 1×1 transparent GIF (HTTP GET, e.g. embedded in HTML <img>)
    # js      — JavaScript snippet that collects browser fingerprint and POSTs back
    # doc     — Redirect to a file download that contains a call-home URL
    # custom  — Developer-uploaded payload file served at the beacon URL
    beacon_type: Mapped[str] = mapped_column(String(50), default="pixel", nullable=False)

    # For custom type: path to developer-uploaded payload stored on disk
    custom_payload_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_payload_filename: Mapped[str | None] = mapped_column(String(500), nullable=True)
    custom_payload_mime: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # What fields this beacon is permitted to collect
    # Always limited to what the HTTP request itself exposes.
    # Options: source_ip, user_agent, headers, referer, browser_fingerprint, timing
    allowed_fields: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_hit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    test_environment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    __table_args__ = (
        Index("ix_beacon_clients_org_inv", "organisation_id", "investigation_id"),
    )


class BeaconHit(Base, UUIDPrimaryKeyMixin):
    """
    Records a single HTTP request to a beacon URL.
    Contains only what the requesting device voluntarily transmitted.
    No code ran on the target — this is a server-side observation of an
    inbound HTTP connection, identical to a web server access log entry.
    """
    __tablename__ = "beacon_hits"

    beacon_client_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # Network layer — observed by PHANTOM server, not reported by client
    observed_source_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    observed_source_port: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # HTTP layer — voluntarily sent by the requesting device
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    referer: Mapped[str | None] = mapped_column(Text, nullable=True)
    accept_language: Mapped[str | None] = mapped_column(String(255), nullable=True)
    accept_encoding: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dnt: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # All request headers (filtered by allowed_fields on the BeaconClient)
    request_headers: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Browser fingerprint data — only present for beacon_type=js
    # Collected by JavaScript running in the browser, voluntarily reported back.
    # This is what the browser itself exposes via standard Web APIs.
    browser_fingerprint: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Timing data from js beacon
    timing: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Evidence link
    evidence_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_authenticated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    __table_args__ = (
        Index("ix_beacon_hits_investigation", "investigation_id"),
        Index("ix_beacon_hits_client", "beacon_client_id"),
    )
