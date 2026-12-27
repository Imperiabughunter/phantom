"""Schemas for SENTINEL: SecurityEvent, DetectionRule, Incident."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SecurityEventCreate(BaseModel):
    event_type: str = Field(min_length=1, max_length=100)
    source_ip: Optional[str] = None
    destination: Optional[str] = None
    user_agent: Optional[str] = None
    session_id: Optional[str] = None
    severity: str = Field(default="info", pattern=r"^(info|low|medium|high|critical)$")
    request_metadata: Dict[str, Any] = Field(default_factory=dict)
    raw_payload: Dict[str, Any] = Field(default_factory=dict)


class SecurityEventResponse(BaseModel):
    id: str
    organisation_id: str
    application_id: Optional[str]
    event_type: str
    source_ip: Optional[str]
    destination: Optional[str]
    user_agent: Optional[str]
    session_id: Optional[str]
    severity: str
    risk_score: float
    matched_rules: List[str]
    request_metadata: dict
    status: str
    incident_id: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class DetectionRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    rule_type: str = Field(pattern=r"^(threshold|pattern|anomaly|composite)$")
    conditions: Dict[str, Any] = Field(default_factory=dict)
    severity: str = Field(default="medium", pattern=r"^(info|low|medium|high|critical)$")
    risk_score: float = Field(default=0.5, ge=0.0, le=1.0)


class DetectionRuleResponse(BaseModel):
    id: str
    organisation_id: str
    name: str
    description: Optional[str]
    rule_type: str
    conditions: dict
    severity: str
    risk_score: float
    is_active: bool
    is_system: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class IncidentResponse(BaseModel):
    id: str
    organisation_id: str
    application_id: Optional[str]
    title: str
    description: Optional[str]
    severity: str
    status: str
    risk_score: float
    source_event_ids: List[str]
    source_ips: List[str]
    indicators: dict
    investigation_id: Optional[str]
    assigned_to: Optional[str]
    resolved_at: Optional[datetime]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class IncidentUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    assigned_to: Optional[str] = None
    severity: Optional[str] = None
