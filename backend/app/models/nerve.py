"""NERVE models: InfrastructureResource, InfrastructureOperation."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class InfrastructureResource(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "infrastructure_resources"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    # mock | virtax
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # machine | disk | network | gateway | port | snapshot
    provider_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # creating | running | stopped | terminated | error
    purpose: Mapped[str] = mapped_column(String(100), nullable=False)
    # decoy | analysis | gateway | other
    related_entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    related_entity_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    provider_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    terminated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_infra_resources_org_type", "organisation_id", "resource_type"),
    )


class InfrastructureOperation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "infrastructure_operations"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    resource_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    operation: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # create_machine | start_machine | stop_machine | terminate_machine | create_disk | etc.
    status: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # pending | running | completed | failed | retrying
    initiated_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    request_payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    response_payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
