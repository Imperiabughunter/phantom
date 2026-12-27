"""SENTINEL API routes: events and incidents."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.schemas.sentinel import (
    DetectionRuleResponse, IncidentResponse, IncidentUpdate, SecurityEventCreate,
    SecurityEventResponse,
)
from app.services import sentinel as sentinel_service

router = APIRouter(prefix="/api/v1", tags=["sentinel"])


def _ip(request: Request):
    return request.client.host if request.client else None


@router.post("/events", response_model=SecurityEventResponse, status_code=201)
async def submit_event(
    data: SecurityEventCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    app_id = ctx.api_key.application_id if ctx.api_key else None
    return await sentinel_service.ingest_event(
        db, ctx.organisation.id, app_id, data,
        ctx.actor_id, ctx.actor_type, _ip(request),
    )


@router.get("/events", response_model=dict)
async def list_events(
    pagination: PaginationParams = Depends(),
    severity: str | None = None,
    event_type: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    events, total = await sentinel_service.list_events(
        db, ctx.organisation.id, pagination.offset, pagination.page_size,
        severity, event_type,
    )
    return {
        "items": [SecurityEventResponse.model_validate(e) for e in events],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/events/{event_id}", response_model=SecurityEventResponse)
async def get_event(
    event_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await sentinel_service.get_event(db, ctx.organisation.id, event_id)


@router.get("/detection-rules", response_model=list[DetectionRuleResponse])
async def list_detection_rules(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.sentinel import DetectionRule
    result = await db.execute(
        select(DetectionRule).where(
            DetectionRule.organisation_id == ctx.organisation.id,
            DetectionRule.is_active == True,
        )
    )
    return list(result.scalars().all())


@router.get("/incidents", response_model=dict)
async def list_incidents(
    pagination: PaginationParams = Depends(),
    status: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    incidents, total = await sentinel_service.list_incidents(
        db, ctx.organisation.id, pagination.offset, pagination.page_size, status
    )
    return {
        "items": [IncidentResponse.model_validate(i) for i in incidents],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/incidents/{incident_id}", response_model=IncidentResponse)
async def get_incident(
    incident_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await sentinel_service.get_incident(db, ctx.organisation.id, incident_id)


@router.patch("/incidents/{incident_id}", response_model=IncidentResponse)
async def update_incident(
    incident_id: str,
    data: IncidentUpdate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await sentinel_service.update_incident(
        db, ctx.organisation.id, incident_id, data, ctx.actor_id, _ip(request)
    )


@router.post("/incidents/{incident_id}/investigate", response_model=IncidentResponse)
async def investigate_incident(
    incident_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await sentinel_service.initiate_investigation(
        db, ctx.organisation.id, incident_id, ctx.actor_id, _ip(request)
    )
