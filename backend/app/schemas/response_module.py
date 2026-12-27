"""Schemas for RESPONSE module: recommendations, actions, approvals."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RecommendationResponse(BaseModel):
    id: str
    organisation_id: str
    investigation_id: Optional[str]
    incident_id: Optional[str]
    source: str
    title: str
    description: str
    action_type: str
    risk_classification: str
    is_production_impacting: bool
    requires_approval: bool
    confidence: float
    evidence_references: List[str]
    action_parameters: Dict[str, Any]
    status: str
    action_id: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class ActionCreate(BaseModel):
    recommendation_id: Optional[str] = None
    investigation_id: Optional[str] = None
    action_type: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=500)
    description: Optional[str] = None
    risk_classification: str = Field(pattern=r"^(low|medium|high|critical)$")
    is_production_impacting: bool = False
    action_parameters: Dict[str, Any] = Field(default_factory=dict)
    rollback_plan: Optional[str] = None


class ActionResponse(BaseModel):
    id: str
    organisation_id: str
    recommendation_id: Optional[str]
    investigation_id: Optional[str]
    action_type: str
    title: str
    description: Optional[str]
    risk_classification: str
    is_production_impacting: bool
    status: str
    action_parameters: Dict[str, Any]
    execution_result: Dict[str, Any]
    error_message: Optional[str]
    initiated_by: Optional[str]
    approved_by: Optional[str]
    executed_at: Optional[datetime]
    completed_at: Optional[datetime]
    rollback_plan: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class ApprovalRequest(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected)$")
    reason: Optional[str] = None


class ApprovalRecordResponse(BaseModel):
    id: str
    action_id: str
    actor_id: str
    actor_type: str
    decision: str
    reason: Optional[str]
    decided_at: datetime

    model_config = {"from_attributes": True}
