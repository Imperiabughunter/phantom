"""Audit logging service — append-only records for every significant operation."""
from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.core import AuditLog


async def audit(
    db: AsyncSession,
    action: str,
    actor_type: str = "system",
    actor_id: Optional[str] = None,
    organisation_id: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    context: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    """Write an audit log entry. Never raises — failures are silently logged."""
    try:
        entry = AuditLog(
            organisation_id=organisation_id,
            actor_id=actor_id,
            actor_type=actor_type,
            action=action,
            target_type=target_type,
            target_id=target_id,
            context=context or {},
            ip_address=ip_address,
        )
        db.add(entry)
        await db.flush()
        return entry
    except Exception as exc:
        # Audit failures must never abort the main operation
        import logging
        logging.getLogger(__name__).error(f"Audit log write failed: {exc}")
        return None
