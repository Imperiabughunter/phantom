"""PARALLEL models: SubmittedFile, AnalysisJob, AnalysisReport."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class SubmittedFile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "submitted_files"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    application_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    md5: Mapped[str] = mapped_column(String(32), nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_extension: Mapped[str | None] = mapped_column(String(50), nullable=True)
    upload_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    is_safe_to_store: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    extra_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    investigation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    incident_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class AnalysisJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "analysis_jobs"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    file_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    analysis_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # static | dynamic | network | combined
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False, index=True)
    # pending | queued | running | completed | failed | cancelled
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    # static_engine | mock_sandbox | virtax_sandbox
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    arq_job_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    __table_args__ = (
        Index("ix_analysis_jobs_org_status", "organisation_id", "status"),
    )


class AnalysisReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "analysis_reports"

    organisation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    job_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    file_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    analysis_type: Mapped[str] = mapped_column(String(100), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Static analysis results
    file_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    strings_extracted: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    imports: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    exports: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    embedded_urls: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    embedded_ips: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    embedded_emails: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    entropy: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_packed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    pe_info: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    # Verdict
    verdict: Mapped[str] = mapped_column(String(100), default="unknown", nullable=False)
    # clean | suspicious | malicious | unknown
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    indicators: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    mitre_techniques: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    raw_results: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
