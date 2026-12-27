"""TRACE service: indicator enrichment with provider abstraction."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.models.trace import IndicatorEnrichment, ThreatIndicator
from app.schemas.trace import IndicatorLookupRequest


# ── Provider abstraction ───────────────────────────────────────────────────────

async def _enrich_ip_free(ip: str) -> dict[str, Any]:
    """Use ip-api.com free tier (no key required) for basic IP enrichment.
    Returns {} and marks unavailable on failure."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"http://ip-api.com/json/{ip}",
                params={"fields": "status,country,countryCode,region,city,isp,org,as,proxy,hosting"},
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "success":
                    return {
                        "country_code": data.get("countryCode"),
                        "country_name": data.get("country"),
                        "region": data.get("region"),
                        "city": data.get("city"),
                        "asn": data.get("as", "").split(" ")[0] if data.get("as") else None,
                        "asn_org": data.get("org"),
                        "network_provider": data.get("isp"),
                        "is_proxy": data.get("proxy", False),
                        "is_datacenter": data.get("hosting", False),
                        "is_vpn": None,  # not available without paid tier
                        "is_tor": None,
                    }
    except Exception:
        pass
    return {}


def _is_private_ip(ip: str) -> bool:
    import ipaddress
    try:
        return ipaddress.ip_address(ip).is_private
    except ValueError:
        return False


# ── Indicator management ───────────────────────────────────────────────────────

async def lookup_indicator(
    db: AsyncSession,
    org_id: str,
    data: IndicatorLookupRequest,
    actor_id: str,
    actor_type: str,
    ip: str | None = None,
) -> tuple[ThreatIndicator, IndicatorEnrichment | None]:
    now = datetime.now(timezone.utc)

    # Upsert indicator
    result = await db.execute(
        select(ThreatIndicator).where(
            ThreatIndicator.organisation_id == org_id,
            ThreatIndicator.indicator_type == data.indicator_type,
            ThreatIndicator.value == data.value,
        )
    )
    indicator = result.scalar_one_or_none()

    if indicator:
        indicator.last_seen = now
        indicator.observation_count += 1
    else:
        indicator = ThreatIndicator(
            organisation_id=org_id,
            indicator_type=data.indicator_type,
            value=data.value,
        )
        if data.investigation_id:
            indicator.source_investigation_ids = [data.investigation_id]
        if data.incident_id:
            indicator.source_incident_ids = [data.incident_id]
        db.add(indicator)
    await db.flush()

    # Check for existing fresh enrichment (cache 1 hour)
    enrichment = None
    if indicator.enrichment_id:
        result = await db.execute(
            select(IndicatorEnrichment).where(IndicatorEnrichment.id == indicator.enrichment_id)
        )
        existing = result.scalar_one_or_none()
        if existing and existing.observed_at > now - timedelta(hours=1):
            enrichment = existing

    if not enrichment:
        enrichment = await _perform_enrichment(db, org_id, indicator)
        indicator.is_enriched = enrichment is not None
        indicator.enrichment_id = enrichment.id if enrichment else None
        await db.flush()

    await audit(db, "trace.indicator_looked_up", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="threat_indicator", target_id=indicator.id,
                context={"type": data.indicator_type, "value": data.value},
                ip_address=ip)

    return indicator, enrichment


async def _perform_enrichment(
    db: AsyncSession, org_id: str, indicator: ThreatIndicator
) -> IndicatorEnrichment | None:
    enrichment_data: dict[str, Any] = {
        "indicator_id": indicator.id,
        "organisation_id": org_id,
        "is_available": False,
        "unavailability_reason": "No enrichment provider configured for this indicator type.",
        "raw_data": {},
    }

    if indicator.indicator_type == "ip":
        if _is_private_ip(indicator.value):
            enrichment_data["is_available"] = True
            enrichment_data["unavailability_reason"] = None
            enrichment_data["country_code"] = "PRIVATE"
            enrichment_data["country_name"] = "Private/Internal Network"
            enrichment_data["network_provider"] = "Internal"
        else:
            ip_data = await _enrich_ip_free(indicator.value)
            if ip_data:
                enrichment_data.update(ip_data)
                enrichment_data["is_available"] = True
                enrichment_data["unavailability_reason"] = None
                enrichment_data["provider"] = "ip-api.com"
            else:
                enrichment_data["provider"] = "ip-api.com"
                enrichment_data["unavailability_reason"] = "Enrichment provider unreachable."

    enrichment_data.setdefault("provider", "internal")

    # Only pass valid column keys
    valid_cols = {c.key for c in IndicatorEnrichment.__table__.columns}
    filtered = {k: v for k, v in enrichment_data.items() if k in valid_cols}
    enrichment = IndicatorEnrichment(**filtered)
    db.add(enrichment)
    await db.flush()
    return enrichment


async def get_indicator(db: AsyncSession, org_id: str, indicator_id: str) -> ThreatIndicator:
    result = await db.execute(
        select(ThreatIndicator).where(
            ThreatIndicator.id == indicator_id, ThreatIndicator.organisation_id == org_id
        )
    )
    ind = result.scalar_one_or_none()
    if not ind:
        raise NotFoundError("Indicator not found.")
    return ind


async def list_indicators(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
    indicator_type: str | None = None,
) -> tuple[list[ThreatIndicator], int]:
    q = select(ThreatIndicator).where(ThreatIndicator.organisation_id == org_id)
    if indicator_type:
        q = q.where(ThreatIndicator.indicator_type == indicator_type)
    q = q.order_by(ThreatIndicator.last_seen.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total
