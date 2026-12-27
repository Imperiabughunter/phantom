"""NERVE and gateway API routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.schemas.nerve import (
    InfrastructureOperationResponse, InfrastructureResourceResponse,
    ProviderHealthResponse,
)
from app.modules.nerve.service import (
    list_operations, list_resources, provider_health,
)

router = APIRouter(prefix="/api/v1/nerve", tags=["nerve"])


@router.get("/health", response_model=ProviderHealthResponse)
async def nerve_health(ctx: AuthContext = Depends(get_auth_context)):
    health = await provider_health()
    return ProviderHealthResponse(**health)


@router.get("/resources", response_model=dict)
async def list_infra_resources(
    pagination: PaginationParams = Depends(),
    resource_type: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    resources, total = await list_resources(
        db, ctx.organisation.id, pagination.offset, pagination.page_size, resource_type
    )
    return {
        "items": [InfrastructureResourceResponse.model_validate(r) for r in resources],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/operations", response_model=dict)
async def list_infra_operations(
    pagination: PaginationParams = Depends(),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    ops, total = await list_operations(
        db, ctx.organisation.id, pagination.offset, pagination.page_size
    )
    return {
        "items": [InfrastructureOperationResponse.model_validate(o) for o in ops],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.post("/cleanup")
async def trigger_cleanup(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    from app.workers.ghost_worker import cleanup_expired_environments_job
    result = await cleanup_expired_environments_job(None)
    return {"message": "Cleanup executed.", "terminated": result.get("terminated", [])}
