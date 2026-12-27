"""Schemas for PARALLEL: file submission, analysis jobs, reports."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class FileSubmitResponse(BaseModel):
    id: str
    organisation_id: str
    original_filename: str
    file_size: int
    sha256: str
    md5: str
    mime_type: Optional[str]
    file_extension: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class AnalysisJobCreate(BaseModel):
    file_id: str
    analysis_type: str = Field(default="static", pattern=r"^(static|dynamic|network|combined)$")


class AnalysisJobResponse(BaseModel):
    id: str
    organisation_id: str
    file_id: str
    analysis_type: str
    status: str
    provider: str
    is_simulated: bool
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error: Optional[str]
    report_id: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class AnalysisReportResponse(BaseModel):
    id: str
    organisation_id: str
    job_id: str
    file_id: str
    analysis_type: str
    is_simulated: bool
    file_type: Optional[str]
    strings_extracted: List[str]
    embedded_urls: List[str]
    embedded_ips: List[str]
    embedded_emails: List[str]
    entropy: Optional[float]
    is_packed: Optional[bool]
    verdict: str
    risk_score: float
    indicators: List[Dict[str, Any]]
    mitre_techniques: List[Dict[str, Any]]
    summary: Optional[str]
    evidence_id: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}
