"""Schemas for INTELLIGENCE: AI reports."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ReportGenerateRequest(BaseModel):
    report_type: str = Field(
        pattern=r"^(incident_summary|behaviour_analysis|technique_mapping|threat_report|recommendations)$"
    )
    investigation_id: Optional[str] = None
    incident_id: Optional[str] = None


class AIReportResponse(BaseModel):
    id: str
    organisation_id: str
    investigation_id: Optional[str]
    incident_id: Optional[str]
    report_type: str
    provider: str
    model: Optional[str]
    is_rule_based: bool
    executive_summary: Optional[str]
    incident_overview: Optional[str]
    observed_activity: List[Dict[str, Any]]
    relevant_indicators: List[Dict[str, Any]]
    possible_techniques: List[Dict[str, Any]]
    mitre_mappings: List[Dict[str, Any]]
    evidence_references: List[str]
    confidence: float
    alternative_explanations: List[str]
    unknowns: List[str]
    recommended_actions: List[Dict[str, Any]]
    generation_error: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}
