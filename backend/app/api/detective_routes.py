"""CYBER DETECTIVE API routes: investigations, callbacks."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.schemas.detective import (
    CallbackClientCreate, CallbackClientCreatedResponse, CallbackClientResponse,
    CallbackClientDeactivateResponse,
    CallbackEventResponse, FindingCreate, FindingResponse, FindingUpdate,
    InvestigationCreate, InvestigationResponse, InvestigationUpdate,
    RelationshipCreate, RelationshipResponse,
)
from app.services import detective as detective_service

router = APIRouter(prefix="/api/v1/detective", tags=["detective"])


def _ip(request: Request):
    return request.client.host if request.client else None


@router.post("/investigations", response_model=InvestigationResponse, status_code=201)
async def create_investigation(
    data: InvestigationCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await detective_service.create_investigation(
        db, ctx.organisation.id, data, ctx.actor_id, _ip(request)
    )


@router.get("/investigations", response_model=dict)
async def list_investigations(
    pagination: PaginationParams = Depends(),
    status: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    invs, total = await detective_service.list_investigations(
        db, ctx.organisation.id, pagination.offset, pagination.page_size, status
    )
    return {
        "items": [InvestigationResponse.model_validate(i) for i in invs],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/investigations/{investigation_id}", response_model=InvestigationResponse)
async def get_investigation(
    investigation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await detective_service.get_investigation(db, ctx.organisation.id, investigation_id)


@router.patch("/investigations/{investigation_id}", response_model=InvestigationResponse)
async def update_investigation(
    investigation_id: str,
    data: InvestigationUpdate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await detective_service.update_investigation(
        db, ctx.organisation.id, investigation_id, data, ctx.actor_id, _ip(request)
    )


@router.get("/investigations/{investigation_id}/timeline", response_model=list[dict])
async def get_timeline(
    investigation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await detective_service.get_investigation_timeline(
        db, ctx.organisation.id, investigation_id
    )


@router.get("/investigations/{investigation_id}/relationships",
            response_model=list[RelationshipResponse])
async def get_relationships(
    investigation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    rels = await detective_service.get_investigation_relationships(
        db, ctx.organisation.id, investigation_id
    )
    return [RelationshipResponse.model_validate(r) for r in rels]


@router.get("/investigations/{investigation_id}/evidence", response_model=list[dict])
async def get_investigation_evidence(
    investigation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    from app.services import vault as vault_service
    evidence, _ = await vault_service.list_evidence(
        db, ctx.organisation.id, investigation_id, offset=0, limit=100
    )
    return [
        {
            "id": e.id, "title": e.title, "evidence_type": e.evidence_type,
            "sha256": e.sha256, "integrity_status": e.integrity_status,
            "collected_at": e.collected_at.isoformat(),
        }
        for e in evidence
    ]


@router.get("/investigations/{investigation_id}/callbacks",
            response_model=list[CallbackEventResponse])
async def get_investigation_callbacks(
    investigation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await detective_service.list_callbacks(db, ctx.organisation.id, investigation_id)


@router.post("/investigations/{investigation_id}/findings",
             response_model=FindingResponse, status_code=201)
async def add_finding(
    investigation_id: str,
    data: FindingCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await detective_service.add_finding(
        db, ctx.organisation.id, investigation_id, data, ctx.actor_id
    )


@router.get("/investigations/{investigation_id}/findings",
            response_model=list[FindingResponse])
async def list_findings(
    investigation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    findings = await detective_service.list_findings(
        db, ctx.organisation.id, investigation_id
    )
    return [FindingResponse.model_validate(f) for f in findings]


@router.patch("/investigations/{investigation_id}/findings/{finding_id}",
              response_model=FindingResponse)
async def update_finding(
    investigation_id: str,
    finding_id: str,
    data: FindingUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await detective_service.update_finding(
        db, ctx.organisation.id, investigation_id, finding_id, data, ctx.actor_id
    )


@router.delete("/investigations/{investigation_id}/findings/{finding_id}",
               status_code=204)
async def delete_finding(
    investigation_id: str,
    finding_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await detective_service.delete_finding(
        db, ctx.organisation.id, investigation_id, finding_id, ctx.actor_id
    )


@router.post("/investigations/{investigation_id}/relationships",
             response_model=RelationshipResponse, status_code=201)
async def add_relationship(
    investigation_id: str,
    data: RelationshipCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await detective_service.add_relationship(
        db, ctx.organisation.id, investigation_id, data, ctx.actor_id
    )


# ── Callbacks ─────────────────────────────────────────────────────────────────

@router.post("/callbacks/register",
             response_model=CallbackClientCreatedResponse, status_code=201)
async def register_callback_client(
    data: CallbackClientCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    client, plaintext_token = await detective_service.register_callback_client(
        db, ctx.organisation.id, data, ctx.actor_id, _ip(request)
    )
    return CallbackClientCreatedResponse(
        id=client.id,
        organisation_id=client.organisation_id,
        investigation_id=client.investigation_id,
        name=client.name,
        description=client.description,
        token_prefix=client.token[:8] + "****" if client.token else None,
        is_active=client.is_active,
        test_environment_id=client.test_environment_id,
        allowed_fields=client.allowed_fields or [],
        max_callbacks=client.max_callbacks,
        callback_count=client.callback_count,
        last_callback_at=client.last_callback_at,
        consent_confirmed=client.consent_confirmed,
        created_at=client.created_at,
        plaintext_token=plaintext_token,
    )


@router.get("/investigations/{investigation_id}/callback-clients",
            response_model=list[CallbackClientResponse])
async def list_callback_clients(
    investigation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    clients = await detective_service.list_callback_clients(
        db, ctx.organisation.id, investigation_id
    )
    return [CallbackClientResponse.model_validate(c) for c in clients]


@router.post("/callbacks/{client_id}/deactivate",
             response_model=CallbackClientDeactivateResponse)
async def deactivate_callback_client(
    client_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    client = await detective_service.deactivate_callback_client(
        db, ctx.organisation.id, client_id, ctx.actor_id, _ip(request)
    )
    return CallbackClientDeactivateResponse(
        id=client.id,
        is_active=client.is_active,
        message="Callback client deactivated.",
    )


@router.get("/callbacks", response_model=list[CallbackEventResponse])
async def list_all_callbacks(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.detective import CallbackEvent
    result = await db.execute(
        select(CallbackEvent).where(
            CallbackEvent.organisation_id == ctx.organisation.id
        ).order_by(CallbackEvent.received_at.desc()).limit(100)
    )
    return list(result.scalars().all())


@router.post("/callbacks/{token}", response_model=CallbackEventResponse, status_code=201)
async def receive_callback(
    token: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Receive an authenticated investigation callback from an authorised test client.

    Note: this route does NOT require the standard bearer/api-key auth, since the
    callback token itself is the credential. Auth context is used only for routing.
    """
    import json as _json
    try:
        body = await request.json()
    except Exception:
        body = {}

    headers = {k: v for k, v in request.headers.items()}

    return await detective_service.receive_callback(
        db,
        token=token,
        source_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        request_metadata=body if isinstance(body, dict) else {},
        headers=headers,
        tls_metadata={},
    )


@router.get("/callbacks/{callback_id}/detail", response_model=CallbackEventResponse)
async def get_callback_detail(
    callback_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.detective import CallbackEvent
    result = await db.execute(
        select(CallbackEvent).where(
            CallbackEvent.id == callback_id,
            CallbackEvent.organisation_id == ctx.organisation.id,
        )
    )
    ev = result.scalar_one_or_none()
    if not ev:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Callback event not found.")
    return ev
