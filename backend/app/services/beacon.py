"""Beacon service — passive HTTP collection from decoy-embedded beacons.

What this does
--------------
A beacon is a URL embedded in decoy content (HTML image tag, JS script tag,
document metadata URL, etc.). When a target's device fetches that URL, their
browser/application sends an HTTP request. PHANTOM records what that request
contains — which is exactly what any standard web server would see in its
access log.

What is collected
-----------------
  - Source IP address as observed by the PHANTOM server (network layer).
  - User-Agent header (voluntarily sent by the browser or HTTP client).
  - Referer header (voluntarily sent when following a link).
  - Accept-Language and Accept-Encoding headers (browser preferences).
  - Other HTTP request headers (opt-in via allowed_fields).
  - For JS beacons: browser fingerprint data the script collects via standard
    Web APIs (screen size, timezone, canvas hash, WebGL renderer, fonts, etc.)
    and POSTs back. The script runs in the target's browser only if they load
    a decoy web page. The script uses only standard browser APIs — no exploits.

What is NOT done
----------------
  - No code is installed on the target device.
  - No persistence mechanism is created.
  - No OS-level information is collected.
  - No commands are executed on the target.
  - No network scanning is performed.
  - The beacon URL itself does not exploit any vulnerability.

Authorisation requirement
--------------------------
Every BeaconClient requires consent_confirmed=True. This field documents that
the operator confirms the beacon will only be embedded in content served to
targets in an authorised test environment they own or have written permission
to test against.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import settings
from app.core.exceptions import AuthenticationError, NotFoundError, ValidationError
from app.models.detective import BeaconClient, BeaconHit
from app.services.detective import get_investigation


# ── Beacon client management ───────────────────────────────────────────────────

async def create_beacon_client(
    db: AsyncSession,
    org_id: str,
    investigation_id: str,
    name: str,
    beacon_type: str,
    allowed_fields: list[str],
    consent_confirmed: bool,
    consent_notes: str | None,
    test_environment_id: str | None,
    description: str | None,
    actor_id: str,
    ip: str | None = None,
) -> tuple[BeaconClient, str]:
    """Create a beacon client. Returns (BeaconClient, plaintext_token).
    Token is embedded in the beacon URL and shown once."""

    await get_investigation(db, org_id, investigation_id)

    if not consent_confirmed:
        raise ValidationError(
            "consent_confirmed must be true. Beacons may only be embedded in content "
            "served to systems you own or have explicit written authorisation to test."
        )

    valid_types = ("pixel", "js", "doc", "custom")
    if beacon_type not in valid_types:
        raise ValidationError(f"beacon_type must be one of: {', '.join(valid_types)}")

    # Only permit fields that HTTP naturally exposes
    permitted = {"source_ip", "user_agent", "headers", "referer", "browser_fingerprint", "timing"}
    invalid = set(allowed_fields) - permitted
    if invalid:
        raise ValidationError(
            f"allowed_fields contains unpermitted values: {invalid}. "
            f"Permitted: {permitted}"
        )

    token = secrets.token_urlsafe(32)  # embedded in beacon URL

    client = BeaconClient(
        organisation_id=org_id,
        investigation_id=investigation_id,
        name=name,
        description=description,
        beacon_token=token,
        beacon_type=beacon_type,
        allowed_fields=allowed_fields,
        consent_confirmed=consent_confirmed,
        consent_notes=consent_notes,
        test_environment_id=test_environment_id,
    )
    db.add(client)
    await db.flush()

    await audit(
        db, "beacon.client_created",
        actor_type="user", actor_id=actor_id,
        organisation_id=org_id,
        target_type="beacon_client", target_id=client.id,
        context={
            "investigation_id": investigation_id,
            "beacon_type": beacon_type,
            "allowed_fields": allowed_fields,
        },
        ip_address=ip,
    )
    return client, token


async def attach_custom_payload(
    db: AsyncSession,
    org_id: str,
    client_id: str,
    filename: str,
    content: bytes,
    mime_type: str,
    actor_id: str,
) -> BeaconClient:
    """Store a developer-uploaded payload for a custom beacon.

    The payload is served verbatim when the beacon URL is fetched.
    PHANTOM makes no modifications to the file. The developer is solely
    responsible for the payload content and any legal implications of
    serving it to targets.
    """
    result = await db.execute(
        select(BeaconClient).where(
            BeaconClient.id == client_id,
            BeaconClient.organisation_id == org_id,
        )
    )
    client = result.scalar_one_or_none()
    if not client:
        raise NotFoundError("Beacon client not found.")

    if client.beacon_type != "custom":
        raise ValidationError(
            "Payload upload is only valid for beacon_type='custom'. "
            "Change the beacon type to 'custom' before uploading a payload."
        )

    # The uploaded name is only for display and download; on disk the name is fixed.
    filename = Path(filename.replace("\\", "/")).name or "payload"
    store_dir = Path(settings.UPLOAD_DIR) / "beacons" / org_id / client_id
    store_dir.mkdir(parents=True, exist_ok=True)
    store_path = store_dir / "payload"
    store_path.write_bytes(content)

    client.custom_payload_path = str(store_path)
    client.custom_payload_filename = filename
    client.custom_payload_mime = mime_type
    await db.flush()

    await audit(
        db, "beacon.payload_uploaded",
        actor_type="user", actor_id=actor_id,
        organisation_id=org_id,
        target_type="beacon_client", target_id=client_id,
        context={"filename": filename, "mime_type": mime_type, "size": len(content)},
    )
    return client


async def list_beacon_clients(
    db: AsyncSession, org_id: str, investigation_id: str,
) -> list[BeaconClient]:
    result = await db.execute(
        select(BeaconClient).where(
            BeaconClient.organisation_id == org_id,
            BeaconClient.investigation_id == investigation_id,
        ).order_by(BeaconClient.created_at.desc())
    )
    return list(result.scalars().all())


async def get_beacon_client(
    db: AsyncSession, org_id: str, client_id: str,
) -> BeaconClient:
    result = await db.execute(
        select(BeaconClient).where(
            BeaconClient.id == client_id,
            BeaconClient.organisation_id == org_id,
        )
    )
    c = result.scalar_one_or_none()
    if not c:
        raise NotFoundError("Beacon client not found.")
    return c


# ── Incoming beacon hit processing ────────────────────────────────────────────

async def receive_beacon_hit(
    db: AsyncSession,
    beacon_token: str,
    source_ip: str | None,
    source_port: int | None,
    user_agent: str | None,
    referer: str | None,
    accept_language: str | None,
    accept_encoding: str | None,
    dnt: str | None,
    all_headers: dict[str, str],
    browser_fingerprint: dict[str, Any],
    timing: dict[str, Any],
) -> BeaconHit:
    """Record an inbound hit on a beacon URL.

    Called when any device fetches a beacon URL. Records only what the
    HTTP request itself contains — passive server-side observation.
    """
    result = await db.execute(
        select(BeaconClient).where(
            BeaconClient.beacon_token == beacon_token,
            BeaconClient.is_active == True,
        )
    )
    client = result.scalar_one_or_none()
    if not client:
        raise AuthenticationError("Invalid or inactive beacon token.")

    if client.expires_at and client.expires_at < datetime.now(timezone.utc):
        raise AuthenticationError("Beacon token has expired.")

    allowed = set(client.allowed_fields)

    # Apply field-level filtering based on allowed_fields
    recorded_headers: dict[str, str] = {}
    if "headers" in allowed:
        # Exclude security-sensitive headers (auth, cookies, forwarded secrets)
        skip = {"authorization", "cookie", "set-cookie", "x-api-key",
                "x-forwarded-for", "proxy-authorization"}
        recorded_headers = {
            k.lower(): v for k, v in all_headers.items()
            if k.lower() not in skip
        }

    hit = BeaconHit(
        beacon_client_id=client.id,
        investigation_id=client.investigation_id,
        organisation_id=client.organisation_id,
        observed_source_ip=source_ip if "source_ip" in allowed else None,
        observed_source_port=source_port if "source_ip" in allowed else None,
        user_agent=user_agent if "user_agent" in allowed else None,
        referer=referer if "referer" in allowed else None,
        accept_language=accept_language,
        accept_encoding=accept_encoding,
        dnt=dnt,
        request_headers=recorded_headers,
        browser_fingerprint=browser_fingerprint if "browser_fingerprint" in allowed else {},
        timing=timing if "timing" in allowed else {},
        is_authenticated=True,
    )
    db.add(hit)
    await db.flush()

    # Auto-create vault evidence linking this beacon hit
    from app.schemas.vault import EvidenceCreate
    from app.services.vault import store_evidence
    ev_data = EvidenceCreate(
        evidence_type="callback",
        title=f"Beacon hit from {source_ip or 'unknown'} — {client.name}",
        description=(
            f"Beacon ({client.beacon_type}) hit received for investigation "
            f"{client.investigation_id}. Source IP: {source_ip or 'unknown'}."
        ),
        source="beacon_infrastructure",
        collection_method="automatic",
        investigation_id=client.investigation_id,
        metadata={
            "beacon_hit_id": hit.id,
            "beacon_client_id": client.id,
            "beacon_type": client.beacon_type,
            "source_ip": source_ip if "source_ip" in allowed else None,
            "user_agent": user_agent if "user_agent" in allowed else None,
        },
        tags=["beacon", "auto-collected"],
    )
    evidence = await store_evidence(
        db, client.organisation_id, ev_data,
        actor_id="system", actor_type="system",
    )
    hit.evidence_id = evidence.id
    await db.flush()

    client.hit_count += 1
    client.last_hit_at = datetime.now(timezone.utc)
    await db.flush()

    await audit(
        db, "beacon.hit_received",
        actor_type="system",
        organisation_id=client.organisation_id,
        target_type="investigation",
        target_id=client.investigation_id,
        context={
            "beacon_client_id": client.id,
            "source_ip": source_ip if "source_ip" in allowed else "redacted",
            "beacon_type": client.beacon_type,
            "evidence_id": evidence.id,
        },
    )

    # Publish real-time update
    from app.core.events import publish
    await publish(client.organisation_id, "beacon.hit", {
        "investigation_id": client.investigation_id,
        "beacon_client_id": client.id,
        "beacon_hit_id": hit.id,
        "source_ip": source_ip if "source_ip" in allowed else None,
    })

    return hit


async def list_beacon_hits(
    db: AsyncSession, org_id: str, investigation_id: str,
    client_id: str | None = None,
    offset: int = 0, limit: int = 50,
) -> tuple[list[BeaconHit], int]:
    from sqlalchemy import func
    q = select(BeaconHit).where(
        BeaconHit.organisation_id == org_id,
        BeaconHit.investigation_id == investigation_id,
    )
    if client_id:
        q = q.where(BeaconHit.beacon_client_id == client_id)
    q = q.order_by(BeaconHit.received_at.desc())
    from sqlalchemy import func
    total = (await db.execute(
        select(func.count()).select_from(q.subquery())
    )).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total
