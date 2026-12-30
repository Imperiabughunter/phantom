"""Schemas for GHOST: DecoyProfile, DecoyEnvironment, DecoySession, RoutingPolicy."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DecoyProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    environment_type: str = Field(pattern=r"^(web_app|api_server|database|ssh_server|custom)$")
    os_image: str = "ubuntu-24.04"
    exposed_services: List[Dict[str, Any]] = Field(default_factory=list)
    synthetic_data_config: Dict[str, Any] = Field(default_factory=dict)
    deception_config: Dict[str, Any] = Field(default_factory=dict)
    resource_limits: Dict[str, Any] = Field(default_factory=dict)
    session_limit: int = Field(default=10, ge=1, le=100)
    lifetime_minutes: int = Field(default=120, ge=5, le=1440)
    network_policy: Dict[str, Any] = Field(default_factory=dict)
    egress_policy: str = Field(default="blocked", pattern=r"^(blocked|monitored|open)$")
    cleanup_policy: str = Field(default="terminate", pattern=r"^(terminate|snapshot|keep)$")


class DecoyProfileResponse(BaseModel):
    id: str
    organisation_id: str
    name: str
    description: Optional[str]
    environment_type: str
    os_image: str
    exposed_services: list
    session_limit: int
    lifetime_minutes: int
    egress_policy: str
    cleanup_policy: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class DecoyEnvironmentCreate(BaseModel):
    profile_id: str
    incident_id: Optional[str] = None


class DecoyEnvironmentResponse(BaseModel):
    id: str
    organisation_id: str
    profile_id: str
    incident_id: Optional[str]
    provider: str
    is_simulated: bool
    status: str
    ip_address: Optional[str]
    exposed_ports: list
    session_count: int
    template_point_id: Optional[str] = None
    created_at: datetime
    terminated_at: Optional[datetime]

    model_config = {"from_attributes": True}


class DecoySessionResponse(BaseModel):
    id: str
    organisation_id: str
    environment_id: str
    source_ip: str
    user_agent: Optional[str]
    protocol: str
    status: str
    ended_at: Optional[datetime]
    duration_seconds: Optional[int]
    activity_count: int
    created_at: datetime
    # Fork fields — populated when PHANTOM_DECOY_FORK is on and a fork was claimed.
    fork_machine_id: Optional[str] = None
    fork_id: Optional[str] = None
    fork_evidence_id: Optional[str] = None
    fork_capture_status: Optional[str] = None

    model_config = {"from_attributes": True}

    @classmethod
    def from_session(cls, s: "DecoySession") -> "DecoySessionResponse":  # type: ignore[override]
        meta = s.extra_metadata or {}
        return cls(
            id=s.id, organisation_id=s.organisation_id, environment_id=s.environment_id,
            source_ip=s.source_ip, user_agent=s.user_agent, protocol=s.protocol,
            status=s.status, ended_at=s.ended_at, duration_seconds=s.duration_seconds,
            activity_count=s.activity_count, created_at=s.created_at,
            fork_machine_id=meta.get("fork_machine_id"),
            fork_id=meta.get("fork_id"),
            # evidence_id and capture_status are populated from the fork record in routes
        )


class DecoyForkResponse(BaseModel):
    id: str
    organisation_id: str
    environment_id: str
    machine_id: str
    template_point_id: str
    evidence_point_id: Optional[str]
    evidence_id: Optional[str]
    session_id: Optional[str]
    status: str
    is_simulated: bool
    capture_started_at: Optional[datetime]
    capture_completed_at: Optional[datetime]
    capture_error: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionActivityResponse(BaseModel):
    id: str
    session_id: str
    activity_type: str
    details: dict
    timestamp: datetime

    model_config = {"from_attributes": True}


class RoutingPolicyCreate(BaseModel):
    application_id: str
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    conditions: Dict[str, Any] = Field(default_factory=dict)
    decoy_profile_id: str
    action: str = "route_to_decoy"
    priority: int = Field(default=100, ge=1, le=1000)


class RoutingPolicyResponse(BaseModel):
    id: str
    organisation_id: str
    application_id: str
    name: str
    description: Optional[str]
    is_active: bool
    conditions: dict
    decoy_profile_id: str
    action: str
    priority: int
    created_at: datetime

    model_config = {"from_attributes": True}
