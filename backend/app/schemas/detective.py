"""Schemas for CYBER DETECTIVE: investigations, findings, relationships, callbacks."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator


class InvestigationCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: Optional[str] = None
    incident_id: Optional[str] = None
    application_id: Optional[str] = None
    source_indicators: List[Dict[str, Any]] = Field(default_factory=list)


INVESTIGATION_STATUSES = {"open", "investigating", "closed", "archived"}


class InvestigationUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = None
    status: Optional[str] = None
    investigator_notes: Optional[str] = None
    assigned_to: Optional[str] = None
    # Attribution fields — updated as evidence accumulates
    attribution_level: Optional[int] = Field(default=None, ge=1, le=5)
    confidence_scores: Optional[Dict[str, Any]] = None
    source_indicators: Optional[List[Dict[str, Any]]] = None

    @model_validator(mode="after")
    def _validate_status(self) -> "InvestigationUpdate":
        if self.status is not None and self.status not in INVESTIGATION_STATUSES:
            raise ValueError(
                f"status must be one of: {', '.join(sorted(INVESTIGATION_STATUSES))}"
            )
        return self


class InvestigationResponse(BaseModel):
    id: str
    organisation_id: str
    application_id: Optional[str]
    incident_id: Optional[str]
    title: str
    description: Optional[str]
    status: str
    source_indicators: List[Dict[str, Any]]
    related_session_ids: List[str]
    related_callback_ids: List[str]
    attribution_level: int
    confidence_scores: Dict[str, Any]
    investigator_notes: Optional[str]
    last_activity_at: Optional[datetime]
    closed_at: Optional[datetime]
    assigned_to: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class FindingCreate(BaseModel):
    finding_type: str = Field(pattern=r"^(observed_fact|inference|hypothesis|unknown)$")
    category: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=500)
    description: str
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_references: List[str] = Field(default_factory=list)
    supporting_data: Dict[str, Any] = Field(default_factory=dict)


class FindingResponse(BaseModel):
    id: str
    investigation_id: str
    finding_type: str
    category: str
    title: str
    description: str
    confidence: float
    evidence_references: List[str]
    supporting_data: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class RelationshipCreate(BaseModel):
    source_type: str
    source_id: str
    target_type: str
    target_id: str
    relationship_type: str
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    evidence_basis: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RelationshipResponse(BaseModel):
    id: str
    investigation_id: str
    source_type: str
    source_id: str
    target_type: str
    target_id: str
    relationship_type: str
    confidence: float
    evidence_basis: Optional[str]
    metadata: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class CallbackClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    investigation_id: str
    test_environment_id: Optional[str] = None
    allowed_fields: List[str] = Field(default_factory=list)
    max_callbacks: int = Field(default=100, ge=1, le=10000)
    consent_confirmed: bool = False
    consent_notes: Optional[str] = None


class CallbackClientResponse(BaseModel):
    id: str
    organisation_id: str
    investigation_id: str
    name: str
    description: Optional[str]
    # Token only shown at creation; thereafter only the prefix
    token_prefix: Optional[str] = None
    is_active: bool
    test_environment_id: Optional[str]
    allowed_fields: List[str]
    max_callbacks: int
    callback_count: int
    last_callback_at: Optional[datetime]
    consent_confirmed: bool
    created_at: datetime

    model_config = {"from_attributes": True}

    @classmethod
    def model_validate(cls, obj, **kwargs):
        data = super().model_validate(obj, **kwargs)
        # Derive token_prefix from stored token
        if hasattr(obj, 'token') and obj.token:
            data.token_prefix = obj.token[:8] + "****"
        return data


class CallbackClientCreatedResponse(BaseModel):
    """Returned once at creation — contains the full plaintext token."""
    id: str
    organisation_id: str
    investigation_id: str
    name: str
    description: Optional[str]
    token_prefix: Optional[str] = None
    is_active: bool
    test_environment_id: Optional[str]
    allowed_fields: List[str]
    max_callbacks: int
    callback_count: int
    last_callback_at: Optional[datetime]
    consent_confirmed: bool
    created_at: datetime
    plaintext_token: str = ""

    model_config = {"from_attributes": True}


class CallbackEventResponse(BaseModel):
    id: str
    investigation_id: str
    organisation_id: str
    client_id: str
    observed_source_ip: Optional[str]
    user_agent: Optional[str]
    tls_metadata: Dict[str, Any]
    request_metadata: Dict[str, Any]
    connection_metadata: Dict[str, Any]
    test_environment_id: Optional[str]
    is_replay: bool
    is_authenticated: bool
    evidence_id: Optional[str]
    received_at: datetime

    model_config = {"from_attributes": True}


class CallbackClientDeactivateResponse(BaseModel):
    id: str
    is_active: bool
    message: str


class FindingUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = None
    finding_type: Optional[str] = Field(
        default=None,
        pattern=r"^(observed_fact|inference|hypothesis|unknown)$",
    )
    category: Optional[str] = Field(default=None, max_length=100)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    evidence_references: Optional[List[str]] = None
    supporting_data: Optional[Dict[str, Any]] = None
