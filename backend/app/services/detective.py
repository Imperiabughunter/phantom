"""CYBER DETECTIVE service: investigations, callbacks, correlation."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from app.models.detective import (
    CallbackClient, CallbackEvent,
    Investigation, InvestigationFinding, InvestigationRelationship,
)
from app.schemas.detective import (
    CallbackClientCreate, FindingCreate, InvestigationCreate,
    InvestigationUpdate, RelationshipCreate,
)


# ── Investigations ─────────────────────────────────────────────────────────────

async def create_investigation(
    db: AsyncSession, org_id: str, data: InvestigationCreate,
    actor_id: str, ip: str | None = None,
) -> Investigation:
    inv = Investigation(
        organisation_id=org_id,
        application_id=data.application_id,
        incident_id=data.incident_id,
        title=data.title,
        description=data.description,
        source_indicators=data.source_indicators,
        last_activity_at=datetime.now(timezone.utc),
    )
    db.add(inv)
    await db.flush()
    await audit(db, "investigation.created", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="investigation", target_id=inv.id,
                ip_address=ip)
    return inv


async def get_investigation(db: AsyncSession, org_id: str, inv_id: str) -> Investigation:
    result = await db.execute(
        select(Investigation).where(
            Investigation.id == inv_id, Investigation.organisation_id == org_id
        )
    )
    inv = result.scalar_one_or_none()
    if not inv:
        raise NotFoundError("Investigation not found.")
    return inv


async def list_investigations(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
    status: str | None = None,
) -> tuple[list[Investigation], int]:
    q = select(Investigation).where(Investigation.organisation_id == org_id)
    if status:
        q = q.where(Investigation.status == status)
    q = q.order_by(Investigation.created_at.desc())
    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def update_investigation(
    db: AsyncSession, org_id: str, inv_id: str, data: InvestigationUpdate,
    actor_id: str, ip: str | None = None,
) -> Investigation:
    inv = await get_investigation(db, org_id, inv_id)
    if data.title is not None:
        inv.title = data.title
    if data.description is not None:
        inv.description = data.description
    if data.status is not None:
        inv.status = data.status
        if data.status == "closed" and not inv.closed_at:
            inv.closed_at = datetime.now(timezone.utc)
    if data.investigator_notes is not None:
        inv.investigator_notes = data.investigator_notes
    if data.assigned_to is not None:
        inv.assigned_to = data.assigned_to
    if data.attribution_level is not None:
        inv.attribution_level = data.attribution_level
    if data.confidence_scores is not None:
        inv.confidence_scores = data.confidence_scores
    if data.source_indicators is not None:
        inv.source_indicators = data.source_indicators
    inv.last_activity_at = datetime.now(timezone.utc)
    await db.flush()
    await audit(db, "investigation.updated", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="investigation", target_id=inv_id,
                ip_address=ip)

    from app.core.events import publish
    await publish(org_id, "investigation.updated", {
        "investigation_id": inv.id,
        "status": inv.status,
        "title": inv.title,
    })
    return inv


async def get_investigation_timeline(
    db: AsyncSession, org_id: str, inv_id: str,
) -> list[dict[str, Any]]:
    """Collect time-ordered events, findings, and callbacks for the investigation."""
    await get_investigation(db, org_id, inv_id)
    timeline = []

    # Findings
    result = await db.execute(
        select(InvestigationFinding).where(InvestigationFinding.investigation_id == inv_id)
    )
    for f in result.scalars().all():
        timeline.append({
            "type": "finding",
            "id": f.id,
            "title": f.title,
            "category": f.category,
            "finding_type": f.finding_type,
            "timestamp": f.created_at.isoformat(),
        })

    # Callbacks
    result = await db.execute(
        select(CallbackEvent).where(CallbackEvent.investigation_id == inv_id)
    )
    for cb in result.scalars().all():
        timeline.append({
            "type": "callback",
            "id": cb.id,
            "observed_source_ip": cb.observed_source_ip,
            "is_authenticated": cb.is_authenticated,
            "timestamp": cb.received_at.isoformat(),
        })

    timeline.sort(key=lambda x: x["timestamp"])
    return timeline


async def get_investigation_relationships(
    db: AsyncSession, org_id: str, inv_id: str,
) -> list[InvestigationRelationship]:
    await get_investigation(db, org_id, inv_id)
    result = await db.execute(
        select(InvestigationRelationship).where(
            InvestigationRelationship.investigation_id == inv_id,
            InvestigationRelationship.organisation_id == org_id,
        )
    )
    return list(result.scalars().all())


# ── Findings ───────────────────────────────────────────────────────────────────

async def add_finding(
    db: AsyncSession, org_id: str, inv_id: str, data: FindingCreate,
    actor_id: str,
) -> InvestigationFinding:
    await get_investigation(db, org_id, inv_id)
    finding = InvestigationFinding(
        investigation_id=inv_id,
        organisation_id=org_id,
        **data.model_dump(),
    )
    db.add(finding)
    await db.flush()
    await audit(db, "investigation.finding_added", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="investigation", target_id=inv_id)
    return finding


async def add_relationship(
    db: AsyncSession, org_id: str, inv_id: str, data: RelationshipCreate,
    actor_id: str,
) -> InvestigationRelationship:
    await get_investigation(db, org_id, inv_id)
    rel = InvestigationRelationship(
        investigation_id=inv_id,
        organisation_id=org_id,
        **data.model_dump(),
    )
    db.add(rel)
    await db.flush()
    return rel


# ── Callbacks ──────────────────────────────────────────────────────────────────

async def register_callback_client(
    db: AsyncSession, org_id: str, data: CallbackClientCreate,
    actor_id: str, ip: str | None = None,
) -> tuple[CallbackClient, str]:
    """Returns (CallbackClient, plaintext_token). Token shown once only."""
    await get_investigation(db, org_id, data.investigation_id)

    if not data.consent_confirmed:
        from app.core.exceptions import ValidationError
        raise ValidationError(
            "consent_confirmed must be true. The callback client may only be used "
            "against systems you own or have explicit written authorisation to test."
        )

    plaintext_token = secrets.token_urlsafe(64)
    token_hash = hashlib.sha256(plaintext_token.encode()).hexdigest()
    # Store only a short prefix for display
    token_display = plaintext_token[:8] + "..."

    client = CallbackClient(
        organisation_id=org_id,
        investigation_id=data.investigation_id,
        name=data.name,
        description=data.description,
        token=plaintext_token[:128],  # store first 128 chars (full token is 86 chars in urlsafe)
        token_hash=token_hash,
        test_environment_id=data.test_environment_id,
        allowed_fields=data.allowed_fields,
        max_callbacks=data.max_callbacks,
        consent_confirmed=data.consent_confirmed,
        consent_notes=data.consent_notes,
    )
    db.add(client)
    await db.flush()

    await audit(db, "callback_client.registered", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="callback_client", target_id=client.id,
                context={"investigation_id": data.investigation_id,
                         "test_environment_id": data.test_environment_id},
                ip_address=ip)
    return client, plaintext_token


async def receive_callback(
    db: AsyncSession,
    token: str,
    source_ip: str | None,
    user_agent: str | None,
    request_metadata: dict,
    headers: dict,
    tls_metadata: dict,
) -> CallbackEvent:
    """Validate and record an incoming callback."""
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    result = await db.execute(
        select(CallbackClient).where(
            CallbackClient.token_hash == token_hash,
            CallbackClient.is_active == True,
        )
    )
    client = result.scalar_one_or_none()
    if not client:
        raise AuthenticationError("Invalid callback token.")

    if client.expires_at and client.expires_at < datetime.now(timezone.utc):
        raise AuthenticationError("Callback token has expired.")

    if client.callback_count >= client.max_callbacks:
        raise AuthenticationError("Callback limit reached for this client.")

    # Replay detection: flag if another event from the same source_ip arrived
    # within the last 10 seconds for this client.
    is_replay = False
    if source_ip:
        from sqlalchemy import func as sa_func
        replay_check = await db.execute(
            select(CallbackEvent).where(
                CallbackEvent.client_id == client.id,
                CallbackEvent.observed_source_ip == source_ip,
                CallbackEvent.received_at >= datetime.now(timezone.utc).replace(
                    second=max(0, datetime.now(timezone.utc).second - 10)
                ),
            ).limit(1)
        )
        is_replay = replay_check.scalar_one_or_none() is not None

    # Filter returned fields to only those in allowed_fields
    allowed = set(client.allowed_fields) if client.allowed_fields else {
        "source_ip", "user_agent", "request_metadata"
    }

    filtered_metadata = {k: v for k, v in request_metadata.items() if k in allowed}
    filtered_headers = {}  # Raw headers not returned unless explicitly allowed

    event = CallbackEvent(
        investigation_id=client.investigation_id,
        organisation_id=client.organisation_id,
        client_id=client.id,
        token_used=token[:16] + "...",
        observed_source_ip=source_ip if "source_ip" in allowed else None,
        user_agent=user_agent if "user_agent" in allowed else None,
        tls_metadata=tls_metadata,
        request_metadata=filtered_metadata,
        connection_metadata={},
        test_environment_id=client.test_environment_id,
        is_authenticated=True,
        is_replay=is_replay,
        raw_headers=filtered_headers,
    )
    db.add(event)
    await db.flush()

    # Auto-create a vault evidence record linking this callback event
    from app.schemas.vault import EvidenceCreate
    from app.services.vault import store_evidence
    ev_data = EvidenceCreate(
        evidence_type="callback",
        title=f"Callback from {source_ip or 'unknown'} — client {client.name}",
        description=(
            f"Authenticated callback received for investigation {client.investigation_id}. "
            f"Source IP: {source_ip or 'unknown'}. Replay: {is_replay}."
        ),
        source="callback_infrastructure",
        collection_method="automatic",
        investigation_id=client.investigation_id,
        metadata={
            "callback_event_id": event.id,
            "client_id": client.id,
            "source_ip": source_ip,
            "user_agent": user_agent,
            "is_replay": is_replay,
        },
        tags=["callback", "auto-collected"],
    )
    evidence = await store_evidence(
        db, client.organisation_id, ev_data,
        actor_id="system", actor_type="system",
    )
    event.evidence_id = evidence.id
    await db.flush()

    client.callback_count += 1
    client.last_callback_at = datetime.now(timezone.utc)

    # Keep related_callback_ids on the investigation up to date
    inv_result = await db.execute(
        select(Investigation).where(Investigation.id == client.investigation_id)
    )
    inv = inv_result.scalar_one_or_none()
    if inv is not None:
        ids = list(inv.related_callback_ids or [])
        if event.id not in ids:
            ids.append(event.id)
        inv.related_callback_ids = ids
        inv.last_activity_at = datetime.now(timezone.utc)

    await db.flush()

    await audit(db, "callback.received", actor_type="system",
                organisation_id=client.organisation_id,
                target_type="investigation", target_id=client.investigation_id,
                context={"client_id": client.id, "source_ip": source_ip,
                         "is_replay": is_replay, "evidence_id": evidence.id})

    return event


async def list_callbacks(
    db: AsyncSession, org_id: str, inv_id: str,
) -> list[CallbackEvent]:
    result = await db.execute(
        select(CallbackEvent).where(
            CallbackEvent.investigation_id == inv_id,
            CallbackEvent.organisation_id == org_id,
        ).order_by(CallbackEvent.received_at.desc())
    )
    return list(result.scalars().all())


# ── Callback client management ────────────────────────────────────────────────

async def list_callback_clients(
    db: AsyncSession, org_id: str, inv_id: str,
) -> list[CallbackClient]:
    await get_investigation(db, org_id, inv_id)
    result = await db.execute(
        select(CallbackClient).where(
            CallbackClient.investigation_id == inv_id,
            CallbackClient.organisation_id == org_id,
        ).order_by(CallbackClient.created_at.desc())
    )
    return list(result.scalars().all())


async def deactivate_callback_client(
    db: AsyncSession, org_id: str, client_id: str,
    actor_id: str, ip: str | None = None,
) -> CallbackClient:
    result = await db.execute(
        select(CallbackClient).where(
            CallbackClient.id == client_id,
            CallbackClient.organisation_id == org_id,
        )
    )
    client = result.scalar_one_or_none()
    if not client:
        raise NotFoundError("Callback client not found.")
    client.is_active = False
    await db.flush()
    await audit(db, "callback_client.deactivated", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="callback_client", target_id=client_id,
                ip_address=ip)
    return client


# ── Finding management ────────────────────────────────────────────────────────

async def list_findings(
    db: AsyncSession, org_id: str, inv_id: str,
) -> list[InvestigationFinding]:
    await get_investigation(db, org_id, inv_id)
    result = await db.execute(
        select(InvestigationFinding).where(
            InvestigationFinding.investigation_id == inv_id,
            InvestigationFinding.organisation_id == org_id,
        ).order_by(InvestigationFinding.created_at.desc())
    )
    return list(result.scalars().all())


async def update_finding(
    db: AsyncSession, org_id: str, inv_id: str, finding_id: str,
    data: "FindingUpdate",
    actor_id: str,
) -> InvestigationFinding:
    from app.schemas.detective import FindingUpdate  # avoid circular at module load
    await get_investigation(db, org_id, inv_id)
    result = await db.execute(
        select(InvestigationFinding).where(
            InvestigationFinding.id == finding_id,
            InvestigationFinding.investigation_id == inv_id,
            InvestigationFinding.organisation_id == org_id,
        )
    )
    finding = result.scalar_one_or_none()
    if not finding:
        raise NotFoundError("Finding not found.")
    if data.title is not None:
        finding.title = data.title
    if data.description is not None:
        finding.description = data.description
    if data.finding_type is not None:
        finding.finding_type = data.finding_type
    if data.category is not None:
        finding.category = data.category
    if data.confidence is not None:
        finding.confidence = data.confidence
    if data.evidence_references is not None:
        finding.evidence_references = data.evidence_references
    if data.supporting_data is not None:
        finding.supporting_data = data.supporting_data
    await db.flush()
    await audit(db, "investigation.finding_updated", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="investigation", target_id=inv_id)
    return finding


async def delete_finding(
    db: AsyncSession, org_id: str, inv_id: str, finding_id: str,
    actor_id: str,
) -> None:
    await get_investigation(db, org_id, inv_id)
    result = await db.execute(
        select(InvestigationFinding).where(
            InvestigationFinding.id == finding_id,
            InvestigationFinding.investigation_id == inv_id,
            InvestigationFinding.organisation_id == org_id,
        )
    )
    finding = result.scalar_one_or_none()
    if not finding:
        raise NotFoundError("Finding not found.")
    await db.delete(finding)
    await db.flush()
    await audit(db, "investigation.finding_deleted", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="investigation", target_id=inv_id)
