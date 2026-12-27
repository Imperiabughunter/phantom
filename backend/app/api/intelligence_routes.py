"""INTELLIGENCE and RESPONSE API routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.schemas.intelligence import AIReportResponse, ReportGenerateRequest
from app.schemas.response_module import (
    ActionCreate, ActionResponse, ApprovalRecordResponse, ApprovalRequest,
    RecommendationResponse,
)
from app.services import intelligence as intel_service
from app.services import response_module as response_service

router = APIRouter(prefix="/api/v1", tags=["intelligence"])


def _ip(request: Request):
    return request.client.host if request.client else None


# ── INTELLIGENCE ───────────────────────────────────────────────────────────────

@router.post("/intelligence/reports", response_model=AIReportResponse, status_code=201)
async def generate_report(
    data: ReportGenerateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await intel_service.generate_report(
        db, ctx.organisation.id, data, ctx.actor_id, ctx.actor_type, _ip(request)
    )


@router.get("/intelligence/reports", response_model=dict)
async def list_reports(
    pagination: PaginationParams = Depends(),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    reports, total = await intel_service.list_reports(
        db, ctx.organisation.id, pagination.offset, pagination.page_size
    )
    return {
        "items": [AIReportResponse.model_validate(r) for r in reports],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/intelligence/reports/{report_id}", response_model=AIReportResponse)
async def get_report(
    report_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await intel_service.get_report(db, ctx.organisation.id, report_id)


@router.get("/intelligence/provider-status")
async def ai_provider_status(
    ctx: AuthContext = Depends(get_auth_context),
):
    from app.services.intelligence import get_ai_provider
    provider = get_ai_provider()
    return {
        "provider": provider.name,
        "is_rule_based": provider.is_rule_based,
        "model": provider.model if hasattr(provider, "model") else None,
        "note": (
            "Rule-based analytical fallback active. Output is deterministic and labelled "
            "as rule-based; it is not model-generated."
            if provider.is_rule_based else "External AI provider configured."
        ),
    }


# ── RESPONSE ──────────────────────────────────────────────────────────────────

@router.get("/response/recommendations", response_model=dict)
async def list_recommendations(
    pagination: PaginationParams = Depends(),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    recs, total = await response_service.list_recommendations(
        db, ctx.organisation.id, pagination.offset, pagination.page_size
    )
    return {
        "items": [RecommendationResponse.model_validate(r) for r in recs],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.post("/response/reports/{report_id}/recommendations",
             response_model=list[RecommendationResponse], status_code=201)
async def create_recommendations_from_report(
    report_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    recs = await response_service.create_recommendation_from_report(
        db, ctx.organisation.id, report_id
    )
    return [RecommendationResponse.model_validate(r) for r in recs]


@router.post("/response/actions", response_model=ActionResponse, status_code=201)
async def create_action(
    data: ActionCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await response_service.create_action(
        db, ctx.organisation.id, data, ctx.actor_id, ctx.actor_type, _ip(request)
    )


@router.post("/response/recommendations/{rec_id}/actions",
             response_model=ActionResponse, status_code=201)
async def create_action_from_recommendation(
    rec_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await response_service.create_action_from_recommendation(
        db, ctx.organisation.id, rec_id, ctx.actor_id, ctx.actor_type, _ip(request)
    )


@router.get("/response/actions", response_model=dict)
async def list_actions(
    pagination: PaginationParams = Depends(),
    status: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    actions, total = await response_service.list_actions(
        db, ctx.organisation.id, pagination.offset, pagination.page_size, status
    )
    return {
        "items": [ActionResponse.model_validate(a) for a in actions],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/response/actions/{action_id}", response_model=ActionResponse)
async def get_action(
    action_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await response_service.get_action(db, ctx.organisation.id, action_id)


@router.post("/response/actions/{action_id}/approve")
async def approve_action(
    action_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    action, record = await response_service.decide_approval(
        db, ctx.organisation.id, action_id,
        ApprovalRequest(decision="approved"),
        ctx.actor_id, ctx.actor_type, _ip(request),
    )
    return {"action": ActionResponse.model_validate(action),
            "approval": ApprovalRecordResponse.model_validate(record)}


@router.post("/response/actions/{action_id}/reject")
async def reject_action(
    action_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    try:
        body = await request.json()
    except Exception:
        body = {}
    action, record = await response_service.decide_approval(
        db, ctx.organisation.id, action_id,
        ApprovalRequest(decision="rejected", reason=body.get("reason")),
        ctx.actor_id, ctx.actor_type, _ip(request),
    )
    return {"action": ActionResponse.model_validate(action),
            "approval": ApprovalRecordResponse.model_validate(record)}


@router.post("/response/actions/{action_id}/execute", response_model=ActionResponse)
async def execute_action(
    action_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await response_service.execute_action(
        db, ctx.organisation.id, action_id, ctx.actor_id, ctx.actor_type, _ip(request)
    )
