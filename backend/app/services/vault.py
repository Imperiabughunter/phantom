"""VAULT service: evidence preservation and integrity verification."""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.models.vault import Evidence, EvidenceAccessRecord
from app.schemas.vault import EvidenceCreate, EvidenceVerifyResponse


async def store_evidence(
    db: AsyncSession,
    org_id: str,
    data: EvidenceCreate,
    actor_id: str,
    actor_type: str,
    file_content: bytes | None = None,
    ip: str | None = None,
) -> Evidence:
    sha256 = None
    stored_path = None
    file_size = None
    mime_type = None

    if file_content:
        sha256 = hashlib.sha256(file_content).hexdigest()
        file_size = len(file_content)

        upload_dir = Path(settings.UPLOAD_DIR) / "evidence" / org_id
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored_path = str(upload_dir / sha256)
        with open(stored_path, "wb") as f:
            f.write(file_content)

    evidence = Evidence(
        organisation_id=org_id,
        investigation_id=data.investigation_id,
        incident_id=data.incident_id,
        event_id=data.event_id,
        file_id=data.file_id,
        evidence_type=data.evidence_type,
        title=data.title,
        description=data.description,
        source=data.source,
        collection_method=data.collection_method,
        sha256=sha256,
        content_hash=sha256,
        integrity_status="verified" if sha256 else "unverified",
        stored_path=stored_path,
        file_size=file_size,
        mime_type=mime_type,
        extra_metadata=data.metadata,
        tags=data.tags,
    )
    db.add(evidence)
    await db.flush()

    await audit(db, "evidence.stored", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="evidence", target_id=evidence.id,
                context={"evidence_type": data.evidence_type, "sha256": sha256},
                ip_address=ip)
    return evidence


async def verify_evidence(
    db: AsyncSession,
    org_id: str,
    evidence_id: str,
    actor_id: str,
    actor_type: str,
    ip: str | None = None,
) -> EvidenceVerifyResponse:
    evidence = await get_evidence(db, org_id, evidence_id)
    now = datetime.now(timezone.utc)

    sha256_match = None
    if evidence.sha256 and evidence.stored_path and os.path.exists(evidence.stored_path):
        with open(evidence.stored_path, "rb") as f:
            current_hash = hashlib.sha256(f.read()).hexdigest()
        sha256_match = current_hash == evidence.sha256
        evidence.integrity_status = "verified" if sha256_match else "tampered"
    elif evidence.sha256 and not evidence.stored_path:
        evidence.integrity_status = "unverified"
        message = "Evidence has a hash but no stored file to verify against."
    else:
        evidence.integrity_status = "unavailable"

    evidence.last_verified_at = now
    evidence.verification_count += 1
    await db.flush()

    # Access record
    access = EvidenceAccessRecord(
        evidence_id=evidence.id,
        organisation_id=org_id,
        actor_id=actor_id,
        actor_type=actor_type,
        action="verified",
        ip_address=ip,
    )
    db.add(access)
    await db.flush()

    await audit(db, "evidence.verified", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="evidence", target_id=evidence_id,
                context={"integrity_status": evidence.integrity_status, "sha256_match": sha256_match},
                ip_address=ip)

    return EvidenceVerifyResponse(
        evidence_id=evidence_id,
        integrity_status=evidence.integrity_status,
        verified_at=now,
        sha256_match=sha256_match,
        message=f"Integrity status: {evidence.integrity_status}",
    )


async def get_evidence(db: AsyncSession, org_id: str, evidence_id: str) -> Evidence:
    result = await db.execute(
        select(Evidence).where(
            Evidence.id == evidence_id, Evidence.organisation_id == org_id
        )
    )
    ev = result.scalar_one_or_none()
    if not ev:
        raise NotFoundError("Evidence not found.")
    return ev


async def list_evidence(
    db: AsyncSession, org_id: str, investigation_id: str | None = None,
    offset: int = 0, limit: int = 20,
) -> tuple[list[Evidence], int]:
    q = select(Evidence).where(Evidence.organisation_id == org_id)
    if investigation_id:
        q = q.where(Evidence.investigation_id == investigation_id)
    q = q.order_by(Evidence.collected_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def get_evidence_history(
    db: AsyncSession, org_id: str, evidence_id: str,
) -> list[EvidenceAccessRecord]:
    await get_evidence(db, org_id, evidence_id)
    result = await db.execute(
        select(EvidenceAccessRecord).where(
            EvidenceAccessRecord.evidence_id == evidence_id,
            EvidenceAccessRecord.organisation_id == org_id,
        ).order_by(EvidenceAccessRecord.accessed_at.desc())
    )
    return list(result.scalars().all())
