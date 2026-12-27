"""Schemas for TRACE: indicators and enrichments."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class IndicatorLookupRequest(BaseModel):
    indicator_type: str = Field(pattern=r"^(ip|domain|url|hash|email|asn)$")
    value: str = Field(min_length=1, max_length=1000)
    investigation_id: Optional[str] = None
    incident_id: Optional[str] = None


class ThreatIndicatorResponse(BaseModel):
    id: str
    organisation_id: str
    indicator_type: str
    value: str
    first_seen: datetime
    last_seen: datetime
    observation_count: int
    risk_score: float
    tags: List[str]
    is_enriched: bool
    enrichment_id: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class IndicatorEnrichmentResponse(BaseModel):
    id: str
    indicator_id: str
    provider: str
    is_available: bool
    unavailability_reason: Optional[str]
    # IP
    asn: Optional[str]
    asn_org: Optional[str]
    network_provider: Optional[str]
    country_code: Optional[str]
    country_name: Optional[str]
    region: Optional[str]
    city: Optional[str]
    is_vpn: Optional[bool]
    is_proxy: Optional[bool]
    is_tor: Optional[bool]
    is_datacenter: Optional[bool]
    # Domain
    registrar: Optional[str]
    registration_date: Optional[datetime]
    dns_records: Dict[str, Any]
    # Reputation
    reputation_score: Optional[float]
    reputation_category: Optional[str]
    known_malicious: Optional[bool]
    observed_at: datetime

    model_config = {"from_attributes": True}
