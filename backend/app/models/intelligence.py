"""INTELLIGENCE models: AIReport."""
from __future__ import annotations

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class AIReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "ai_reports"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    investigation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    report_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # incident_summary | behaviour_analysis | technique_mapping | threat_report | recommendations

    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    # openai | rule_based
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_rule_based: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # True = rule-based fallback, clearly not AI-generated

    executive_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    incident_overview: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_activity: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    relevant_indicators: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    possible_techniques: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    mitre_mappings: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    evidence_references: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    alternative_explanations: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    unknowns: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    recommended_actions: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    full_report: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    tokens_used: Mapped[int | None] = mapped_column(Integer, default=None, nullable=True)
    generation_error: Mapped[str | None] = mapped_column(Text, nullable=True)
