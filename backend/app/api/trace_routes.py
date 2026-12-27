"""TRACE API routes: indicator lookups and listings."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.schemas.trace import (
    IndicatorEnrichmentResponse, IndicatorLookupRequest, ThreatIndicatorResponse,
)
from app.services import trace as trace_service

router = APIRouter(prefix="/api/v1/trace", tags=["trace"])


def _ip(request: Request):
    return request.client.host if request.client else None


@router.post("/lookup", response_model=dict)
async def lookup_indicator(
    data: IndicatorLookupRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    indicator, enrichment = await trace_service.lookup_indicator(
        db, ctx.organisation.id, data, ctx.actor_id, ctx.actor_type, _ip(request)
    )
    return {
        "indicator": ThreatIndicatorResponse.model_validate(indicator),
        "enrichment": IndicatorEnrichmentResponse.model_validate(enrichment)
        if enrichment else None,
    }


@router.get("/indicators", response_model=dict)
async def list_indicators(
    pagination: PaginationParams = Depends(),
    indicator_type: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    indicators, total = await trace_service.list_indicators(
        db, ctx.organisation.id, pagination.offset, pagination.page_size, indicator_type
    )
    return {
        "items": [ThreatIndicatorResponse.model_validate(i) for i in indicators],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/indicators/{indicator_id}", response_model=ThreatIndicatorResponse)
async def get_indicator(
    indicator_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await trace_service.get_indicator(db, ctx.organisation.id, indicator_id)


@router.get("/indicators/{indicator_id}/relationships", response_model=list[dict])
async def get_indicator_relationships(
    indicator_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    indicator = await trace_service.get_indicator(db, ctx.organisation.id, indicator_id)
    relationships = []
    for inv_id in indicator.source_investigation_ids:
        relationships.append({
            "target_type": "investigation", "target_id": inv_id,
            "relationship_type": "observed_in",
        })
    for inc_id in indicator.source_incident_ids:
        relationships.append({
            "target_type": "incident", "target_id": inc_id,
            "relationship_type": "observed_in",
        })
    return relationships
