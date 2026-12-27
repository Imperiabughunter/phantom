"""RESPONSE models: ResponseRecommendation, ResponseAction, ApprovalRecord."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ResponseRecommendation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "response_recommendations"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    investigation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    # ai_generated | rule_based | manual
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    action_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # block_ip | rate_limit | isolate_session | notify | investigate | custom
    risk_classification: Mapped[str] = mapped_column(String(50), nullable=False)
    # low | medium | high | critical
    is_production_impacting: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_references: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    action_parameters: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False, index=True)
    # pending | approved | rejected | executing | completed | failed
    action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class ResponseAction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "response_actions"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    recommendation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    investigation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    action_type: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_classification: Mapped[str] = mapped_column(String(50), nullable=False)
    is_production_impacting: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending_approval", nullable=False, index=True)
    # pending_approval | approved | rejected | executing | completed | failed | rolled_back
    action_parameters: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    execution_result: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    initiated_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rollback_plan: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_response_actions_org_status", "organisation_id", "status"),
    )


class ApprovalRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "approval_records"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    action_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    actor_id: Mapped[str] = mapped_column(String(36), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(50), nullable=False)
    decision: Mapped[str] = mapped_column(String(50), nullable=False)
    # approved | rejected
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    extra_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
