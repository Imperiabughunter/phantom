"""Schemas for VAULT: evidence management."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EvidenceCreate(BaseModel):
    evidence_type: str = Field(
        pattern=r"^(file|event|session|callback|network|analysis_report|screenshot|snapshot|custom)$"
    )
    title: str = Field(min_length=1, max_length=500)
    description: Optional[str] = None
    source: str = Field(min_length=1, max_length=255)
    collection_method: str = Field(
        default="api_submission",
        pattern=r"^(automatic|manual|api_submission|system_generated)$",
    )
    investigation_id: Optional[str] = None
    incident_id: Optional[str] = None
    event_id: Optional[str] = None
    file_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)


class EvidenceResponse(BaseModel):
    id: str
    organisation_id: str
    investigation_id: Optional[str]
    incident_id: Optional[str]
    event_id: Optional[str]
    file_id: Optional[str]
    evidence_type: str
    title: str
    description: Optional[str]
    source: str
    collection_method: str
    sha256: Optional[str]
    integrity_status: str
    last_verified_at: Optional[datetime]
    verification_count: int
    file_size: Optional[int]
    mime_type: Optional[str]
    collected_at: datetime
    extra_metadata: Dict[str, Any] = Field(default_factory=dict, alias="extra_metadata")
    tags: List[str]
    is_exported: bool
    created_at: datetime

    model_config = {"from_attributes": True, "populate_by_name": True}


class EvidenceVerifyResponse(BaseModel):
    evidence_id: str
    integrity_status: str
    verified_at: datetime
    sha256_match: Optional[bool]
    message: str


class EvidenceAccessRecordResponse(BaseModel):
    id: str
    evidence_id: str
    actor_id: str
    actor_type: str
    action: str
    ip_address: Optional[str]
    accessed_at: datetime

    model_config = {"from_attributes": True}
