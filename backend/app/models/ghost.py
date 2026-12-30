"""GHOST models: DecoyProfile, DecoyEnvironment, DecoySession, SessionActivity, RoutingPolicy."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class DecoyProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "decoy_profiles"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    environment_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # web_app | api_server | database | ssh_server | custom
    os_image: Mapped[str] = mapped_column(String(255), default="ubuntu-24.04", nullable=False)
    exposed_services: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    synthetic_data_config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    deception_config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    resource_limits: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    session_limit: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    lifetime_minutes: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    network_policy: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    egress_policy: Mapped[str] = mapped_column(String(50), default="blocked", nullable=False)
    cleanup_policy: Mapped[str] = mapped_column(String(50), default="terminate", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class DecoyEnvironment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "decoy_environments"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    profile_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    # mock | virtax
    provider_resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="provisioning", nullable=False, index=True)
    # provisioning | running | resetting | terminated | failed
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    network_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    exposed_ports: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    session_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    provider_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    # Point captured once from the shared template machine (source for all forks).
    # Null when PHANTOM_DECOY_FORK is off or provisioning has not completed yet.
    template_point_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    terminated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    termination_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    __table_args__ = (
        Index("ix_decoy_environments_org_status", "organisation_id", "status"),
    )


class DecoySession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "decoy_sessions"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    environment_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_ip: Mapped[str] = mapped_column(String(45), nullable=False, index=True)
    source_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    protocol: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False, index=True)
    # active | ended | terminated
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    activity_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    investigation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    extra_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class SessionActivity(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "session_activities"

    session_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    activity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # http_request | ssh_command | file_access | login_attempt | custom
    details: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


class RoutingPolicy(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "routing_policies"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    application_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    conditions: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    # risk_score_threshold, source_ip_ranges, event_types, etc.
    decoy_profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(50), default="route_to_decoy", nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)


class DecoyFork(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A single private fork of a decoy environment, assigned to one attacker session.

    Lifecycle:
      ready       — provisioned from the template point, waiting in the pool
      claimed     — assigned to a session; session_id is set
      captured    — evidence snapshot taken; evidence_id is set
      capture_failed — capture was attempted but failed; machine kept for manual review
      terminated  — machine removed

    A fork is never the template machine. template_point_id always points to the
    clean capture of the shared environment. Only forks with activity_count > 0
    are captured before removal.
    """
    __tablename__ = "decoy_forks"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    environment_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    # Provider machine id of this fork
    machine_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # Point this fork was created from (the template point, not an evidence point)
    template_point_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # Point captured at end-of-session as evidence (different from template_point_id)
    evidence_point_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Vault evidence record id
    evidence_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    # Session that owns this fork (null while in pool)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(50), default="ready", nullable=False, index=True)
    # ready | claimed | captured | capture_failed | terminated
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Capture timing, measured on the real cluster
    capture_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    capture_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    capture_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_decoy_forks_env_status", "environment_id", "status"),
        Index("ix_decoy_forks_org", "organisation_id"),
    )
