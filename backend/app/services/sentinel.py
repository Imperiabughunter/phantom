"""SENTINEL service: event ingestion, detection, incident management."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.exceptions import NotFoundError
from app.models.mixins import utcnow
from app.models.sentinel import DetectionRule, Incident, SecurityEvent
from app.schemas.sentinel import (
    DetectionRuleCreate, IncidentUpdate, SecurityEventCreate,
)

# ── Built-in detection rules ───────────────────────────────────────────────────

SYSTEM_RULES = [
    {
        "name": "Repeated Authentication Failures",
        "rule_type": "threshold",
        "conditions": {"event_type": "authentication_failure", "threshold": 5, "window_minutes": 10},
        "severity": "high",
        "risk_score": 0.8,
    },
    {
        "name": "Admin Endpoint Access",
        "rule_type": "pattern",
        "conditions": {"destination_pattern": r"/admin", "event_type": "http_request"},
        "severity": "medium",
        "risk_score": 0.6,
    },
    {
        "name": "Endpoint Enumeration",
        "rule_type": "threshold",
        "conditions": {"event_type": "http_request", "threshold": 50, "window_minutes": 1},
        "severity": "high",
        "risk_score": 0.75,
    },
    {
        "name": "Scanner Path",
        "rule_type": "pattern",
        "conditions": {"event_type": "http_request",
                       "destination_pattern": r"/\.(env|git|aws|ssh)\b|/wp-(login|admin)|/phpmyadmin|/etc/passwd"},
        "severity": "high",
        "risk_score": 0.85,
    },
    {
        "name": "Suspicious File Submission",
        "rule_type": "pattern",
        "conditions": {"event_type": "file_submission"},
        "severity": "medium",
        "risk_score": 0.55,
    },
    {
        "name": "Known Threat Indicator Match",
        "rule_type": "pattern",
        "conditions": {"event_type": "threat_indicator_match"},
        "severity": "critical",
        "risk_score": 0.95,
    },
]


async def ensure_system_rules(db: AsyncSession, org_id: str) -> None:
    """Seed system detection rules for a new organisation if not present."""
    for rule_data in SYSTEM_RULES:
        result = await db.execute(
            select(DetectionRule).where(
                DetectionRule.organisation_id == org_id,
                DetectionRule.name == rule_data["name"],
                DetectionRule.is_system == True,
            )
        )
        if not result.scalar_one_or_none():
            rule = DetectionRule(
                organisation_id=org_id,
                is_system=True,
                **rule_data,
            )
            db.add(rule)
    await db.flush()


# ── Event scoring ──────────────────────────────────────────────────────────────

async def evaluate_event(
    db: AsyncSession, event: SecurityEvent, org_id: str
) -> tuple[float, list[str]]:
    """Return (risk_score, matched_rule_ids)."""
    result = await db.execute(
        select(DetectionRule).where(
            DetectionRule.organisation_id == org_id, DetectionRule.is_active == True
        )
    )
    rules = result.scalars().all()

    max_score = 0.0
    matched = []

    for rule in rules:
        conditions = rule.conditions or {}
        matched_rule = False

        if rule.rule_type == "threshold":
            if conditions.get("event_type") == event.event_type:
                since = utcnow() - timedelta(minutes=conditions.get("window_minutes", 10))
                seen = (await db.execute(
                    select(func.count()).select_from(SecurityEvent).where(
                        SecurityEvent.organisation_id == org_id,
                        SecurityEvent.event_type == event.event_type,
                        SecurityEvent.source_ip == event.source_ip,
                        SecurityEvent.created_at >= since,
                    )
                )).scalar_one()
                matched_rule = seen >= conditions.get("threshold", 1)

        elif rule.rule_type == "pattern":
            # Every condition a rule names has to hold.
            pattern = conditions.get("destination_pattern")
            matched_rule = bool(conditions.get("event_type") or pattern) and (
                conditions.get("event_type") in (None, event.event_type)
                and (not pattern or bool(re.search(pattern, event.destination or "", re.IGNORECASE)))
            )

        if matched_rule:
            matched.append(rule.id)
            if rule.risk_score > max_score:
                max_score = rule.risk_score
                # Also raise event severity if rule severity is higher
                severity_order = ["info", "low", "medium", "high", "critical"]
                if severity_order.index(rule.severity) > severity_order.index(event.severity):
                    event.severity = rule.severity

    return max_score, matched


async def source_risk(
    db: AsyncSession, org_id: str, app_id: str, source_ip: str, path: str, minutes: int = 30,
) -> float:
    """How risky a request is: by what it asks for, and by what this address did to the application lately."""
    recent = (await db.execute(
        select(func.max(SecurityEvent.risk_score)).where(
            SecurityEvent.organisation_id == org_id,
            SecurityEvent.application_id == app_id,
            SecurityEvent.source_ip == source_ip,
            SecurityEvent.created_at >= utcnow() - timedelta(minutes=minutes),
        )
    )).scalar_one()
    request = SecurityEvent(event_type="http_request", source_ip=source_ip, destination=path, severity="info")
    return max(recent or 0.0, (await evaluate_event(db, request, org_id))[0])


# ── Event ingestion ────────────────────────────────────────────────────────────

async def ingest_event(
    db: AsyncSession,
    org_id: str,
    app_id: str | None,
    data: SecurityEventCreate,
    actor_id: str,
    actor_type: str,
    ip: str | None = None,
) -> SecurityEvent:
    event = SecurityEvent(
        organisation_id=org_id,
        application_id=app_id,
        event_type=data.event_type,
        source_ip=data.source_ip,
        destination=data.destination,
        user_agent=data.user_agent,
        session_id=data.session_id,
        severity=data.severity,
        request_metadata=data.request_metadata,
        raw_payload=data.raw_payload,
    )
    db.add(event)
    await db.flush()

    # Evaluate against detection rules
    risk_score, matched_rules = await evaluate_event(db, event, org_id)
    event.risk_score = risk_score
    event.matched_rules = matched_rules
    event.status = "processing"
    await db.flush()

    # Auto-create incident for high-risk events
    incident = None
    if risk_score >= 0.6:
        incident = await create_incident_from_event(db, event, org_id)
        event.incident_id = incident.id

    event.status = "investigated" if incident else "new"
    await db.flush()

    await audit(
        db, "event.ingested", actor_type=actor_type, actor_id=actor_id,
        organisation_id=org_id, target_type="security_event", target_id=event.id,
        context={"event_type": data.event_type, "risk_score": risk_score,
                 "incident_created": incident.id if incident else None},
        ip_address=ip,
    )

    # Publish real-time updates
    from app.core.events import publish
    await publish(org_id, "event.ingested", {
        "event_id": event.id, "event_type": event.event_type,
        "severity": event.severity, "risk_score": risk_score,
        "source_ip": event.source_ip,
    })
    if incident:
        await publish(org_id, "incident.created", {
            "incident_id": incident.id, "title": incident.title,
            "severity": incident.severity, "risk_score": incident.risk_score,
        })

    return event


async def create_incident_from_event(
    db: AsyncSession, event: SecurityEvent, org_id: str
) -> Incident:
    severity_map = {
        "info": "low", "low": "low", "medium": "medium", "high": "high", "critical": "critical"
    }
    incident = Incident(
        organisation_id=org_id,
        application_id=event.application_id,
        title=f"{event.event_type.replace('_', ' ').title()} from {event.source_ip or 'unknown'}",
        description=f"Automatically created from security event {event.id}",
        severity=severity_map.get(event.severity, "medium"),
        risk_score=event.risk_score,
        source_event_ids=[event.id],
        source_ips=[event.source_ip] if event.source_ip else [],
        indicators={"event_type": event.event_type, "matched_rules": event.matched_rules},
    )
    db.add(incident)
    await db.flush()
    return incident


# ── Incident management ────────────────────────────────────────────────────────

async def list_events(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
    severity: str | None = None, event_type: str | None = None,
) -> tuple[list[SecurityEvent], int]:
    q = select(SecurityEvent).where(SecurityEvent.organisation_id == org_id)
    if severity:
        q = q.where(SecurityEvent.severity == severity)
    if event_type:
        q = q.where(SecurityEvent.event_type == event_type)
    q = q.order_by(SecurityEvent.created_at.desc())

    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def get_event(db: AsyncSession, org_id: str, event_id: str) -> SecurityEvent:
    result = await db.execute(
        select(SecurityEvent).where(
            SecurityEvent.id == event_id, SecurityEvent.organisation_id == org_id
        )
    )
    ev = result.scalar_one_or_none()
    if not ev:
        raise NotFoundError("Security event not found.")
    return ev


async def list_incidents(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
    status: str | None = None,
) -> tuple[list[Incident], int]:
    q = select(Incident).where(Incident.organisation_id == org_id)
    if status:
        q = q.where(Incident.status == status)
    q = q.order_by(Incident.created_at.desc())

    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def get_incident(db: AsyncSession, org_id: str, incident_id: str) -> Incident:
    result = await db.execute(
        select(Incident).where(
            Incident.id == incident_id, Incident.organisation_id == org_id
        )
    )
    inc = result.scalar_one_or_none()
    if not inc:
        raise NotFoundError("Incident not found.")
    return inc


async def update_incident(
    db: AsyncSession, org_id: str, incident_id: str, data: IncidentUpdate,
    actor_id: str, ip: str | None = None,
) -> Incident:
    inc = await get_incident(db, org_id, incident_id)
    if data.status is not None:
        inc.status = data.status
        if data.status in ("resolved", "closed") and not inc.resolved_at:
            inc.resolved_at = datetime.now(timezone.utc)
    if data.notes is not None:
        inc.notes = data.notes
    if data.assigned_to is not None:
        inc.assigned_to = data.assigned_to
    if data.severity is not None:
        inc.severity = data.severity
    await db.flush()
    await audit(db, "incident.updated", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="incident", target_id=incident_id,
                ip_address=ip)
    return inc


async def initiate_investigation(
    db: AsyncSession, org_id: str, incident_id: str,
    actor_id: str, ip: str | None = None,
) -> Incident:
    inc = await get_incident(db, org_id, incident_id)

    if not inc.investigation_id:
        from app.services.detective import create_investigation
        from app.schemas.detective import InvestigationCreate
        inv = await create_investigation(
            db, org_id,
            InvestigationCreate(
                title=f"Investigation: {inc.title}",
                description=inc.description,
                incident_id=inc.id,
                application_id=inc.application_id,
                source_indicators=[
                    {"type": "ip", "value": ip_val} for ip_val in inc.source_ips
                ],
            ),
            actor_id=actor_id,
            ip=ip,
        )
        inc.investigation_id = inv.id
        inc.status = "investigating"
        await db.flush()

    await audit(db, "incident.investigate_initiated", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="incident", target_id=incident_id,
                ip_address=ip)
    return inc
