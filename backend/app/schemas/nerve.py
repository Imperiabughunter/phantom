"""Schemas for NERVE: infrastructure resources and operations."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class InfrastructureResourceResponse(BaseModel):
    id: str
    organisation_id: str
    provider: str
    is_simulated: bool
    resource_type: str
    provider_id: Optional[str]
    name: str
    status: str
    purpose: str
    related_entity_id: Optional[str]
    related_entity_type: Optional[str]
    provider_metadata: Dict[str, Any]
    terminated_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class InfrastructureOperationResponse(BaseModel):
    id: str
    organisation_id: str
    resource_id: Optional[str]
    provider: str
    is_simulated: bool
    operation: str
    status: str
    error_message: Optional[str]
    duration_ms: Optional[float]
    retry_count: int
    completed_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class ProviderHealthResponse(BaseModel):
    provider: str
    is_simulated: bool
    status: str
    # healthy | degraded | unavailable
    message: str
    checked_at: datetime
    details: Dict[str, Any] = {}
