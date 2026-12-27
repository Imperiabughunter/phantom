"""NERVE service: resource registry and operation tracking."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.models.nerve import InfrastructureOperation, InfrastructureResource
from app.modules.nerve.provider import BaseProvider, get_provider


async def provider_health() -> dict[str, Any]:
    provider = get_provider()
    return await provider.health_check()


async def record_operation(
    db: AsyncSession,
    org_id: str,
    operation: str,
    result,
    resource_id: str | None = None,
    initiated_by: str | None = None,
    request_payload: dict | None = None,
) -> InfrastructureOperation:
    op = InfrastructureOperation(
        organisation_id=org_id,
        resource_id=resource_id,
        provider=result.provider,
        is_simulated=result.simulated,
        operation=operation,
        status="completed" if result.status == "completed" else "failed",
        request_payload=request_payload or {},
        response_payload=result.to_dict(),
        error_message=result.error,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(op)
    await db.flush()
    return op


async def provision_machine(
    db: AsyncSession,
    org_id: str,
    name: str,
    image: str,
    resources: dict[str, Any],
    purpose: str,
    related_entity_id: str | None,
    related_entity_type: str | None,
    actor_id: str,
) -> tuple[InfrastructureResource | None, InfrastructureOperation]:
    provider = get_provider()
    start = time.monotonic()
    result = await provider.create_machine(name, image, resources, purpose)
    duration_ms = (time.monotonic() - start) * 1000

    resource = None
    if result.status == "completed" and result.resource_id:
        resource = InfrastructureResource(
            organisation_id=org_id,
            provider=provider.name,
            is_simulated=provider.is_simulated,
            resource_type="machine",
            provider_id=result.resource_id,
            name=name,
            status="running",
            purpose=purpose,
            related_entity_id=related_entity_id,
            related_entity_type=related_entity_type,
            provider_metadata=result.metadata,
        )
        db.add(resource)
        await db.flush()

    op = await record_operation(
        db, org_id, "create_machine", result,
        resource_id=resource.id if resource else None,
        initiated_by=actor_id,
        request_payload={"name": name, "image": image, "purpose": purpose},
    )
    op.duration_ms = duration_ms
    await db.flush()

    await audit(db, "infrastructure.machine_provisioned", actor_type="user", actor_id=actor_id,
                organisation_id=org_id,
                target_type="infrastructure_resource",
                target_id=resource.id if resource else None,
                context={"provider": provider.name, "simulated": provider.is_simulated,
                         "status": result.status, "error": result.error})
    return resource, op


async def list_resources(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
    resource_type: str | None = None,
) -> tuple[list[InfrastructureResource], int]:
    q = select(InfrastructureResource).where(InfrastructureResource.organisation_id == org_id)
    if resource_type:
        q = q.where(InfrastructureResource.resource_type == resource_type)
    q = q.order_by(InfrastructureResource.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def list_operations(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
) -> tuple[list[InfrastructureOperation], int]:
    q = select(InfrastructureOperation).where(
        InfrastructureOperation.organisation_id == org_id
    ).order_by(InfrastructureOperation.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total
