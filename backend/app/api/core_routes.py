"""Core API routes: auth, organisations, applications, API keys, audit."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import (
    AuthContext, PaginationParams, get_auth_context, get_current_user,
    get_current_organisation,
)
from app.core.exceptions import NotFoundError
from app.database.base import get_db
from app.models.core import AuditLog
from app.schemas.common import MessageResponse
from app.schemas.core import (
    APIKeyCreate, APIKeyCreatedResponse, APIKeyResponse, APIKeyRotateResponse,
    ApplicationCreate, ApplicationResponse, ApplicationUpdate,
    AuditLogResponse, LoginRequest, OrganisationCreate, OrganisationResponse,
    OrganisationUpdate, RefreshRequest, RegisterRequest, TokenResponse,
    UserResponse,
)
from app.services import auth as auth_service
from app.services import organisations as org_service

router = APIRouter(prefix="/api/v1", tags=["core"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ── Auth ───────────────────────────────────────────────────────────────────────

@router.post("/auth/register", response_model=UserResponse, status_code=201)
async def register(data: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)):
    return await auth_service.register_user(db, data, _client_ip(request))


@router.post("/auth/login", response_model=TokenResponse)
async def login(data: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    return await auth_service.login_user(db, data, _client_ip(request))


@router.post("/auth/refresh", response_model=TokenResponse)
async def refresh(data: RefreshRequest, db: AsyncSession = Depends(get_db)):
    return await auth_service.refresh_tokens(db, data.refresh_token)


@router.get("/auth/me", response_model=UserResponse)
async def me(user=Depends(get_current_user)):
    return user


# ── Organisations ─────────────────────────────────────────────────────────────

@router.get("/organisations", response_model=list[OrganisationResponse])
async def list_my_organisations(
    user=Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    return await org_service.get_user_organisations(db, user)


@router.post("/organisations", response_model=OrganisationResponse, status_code=201)
async def create_organisation(
    data: OrganisationCreate,
    request: Request,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.create_organisation(db, data, user, _client_ip(request))


@router.patch("/organisations/{org_id}", response_model=OrganisationResponse)
async def update_organisation(
    org_id: str,
    data: OrganisationUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    org=Depends(get_current_organisation),
    user=Depends(get_current_user),
):
    if org.id != org_id:
        raise NotFoundError("Organisation not found.")
    return await org_service.update_organisation(db, org, data, user.id, _client_ip(request))


# ── Applications ───────────────────────────────────────────────────────────────

@router.get("/applications", response_model=list[ApplicationResponse])
async def list_applications(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.list_applications(db, ctx.organisation.id)


@router.post("/applications", response_model=ApplicationResponse, status_code=201)
async def create_application(
    data: ApplicationCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.create_application(
        db, ctx.organisation, data, ctx.actor_id, _client_ip(request)
    )


@router.patch("/applications/{app_id}", response_model=ApplicationResponse)
async def update_application(
    app_id: str,
    data: ApplicationUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    app = await org_service.get_application(db, ctx.organisation.id, app_id)
    if data.name is not None:
        app.name = data.name
    if data.description is not None:
        app.description = data.description
    if data.environment is not None:
        app.environment = data.environment
    if data.is_active is not None:
        app.is_active = data.is_active
    await db.flush()
    return app


@router.get("/applications/{app_id}", response_model=ApplicationResponse)
async def get_application(
    app_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.get_application(db, ctx.organisation.id, app_id)


# ── API Keys ───────────────────────────────────────────────────────────────────

@router.post("/api-keys", response_model=APIKeyCreatedResponse, status_code=201)
async def create_api_key(
    data: APIKeyCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    api_key, plaintext = await org_service.create_api_key(
        db, ctx.organisation, data, ctx.actor_id, _client_ip(request)
    )
    return APIKeyCreatedResponse(
        id=api_key.id,
        organisation_id=api_key.organisation_id,
        application_id=api_key.application_id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        permissions=api_key.permissions or [],
        is_active=api_key.is_active,
        last_used_at=api_key.last_used_at,
        expires_at=api_key.expires_at,
        usage_count=api_key.usage_count,
        created_at=api_key.created_at,
        plaintext_key=plaintext,
    )


@router.get("/api-keys", response_model=list[APIKeyResponse])
async def list_api_keys(
    application_id: Optional[str] = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.list_api_keys(db, ctx.organisation.id, application_id)


@router.post("/api-keys/{key_id}/rotate", response_model=APIKeyRotateResponse)
async def rotate_api_key(
    key_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    key, plaintext = await org_service.rotate_api_key(
        db, ctx.organisation.id, key_id, ctx.actor_id, _client_ip(request)
    )
    return APIKeyRotateResponse(id=key.id, plaintext_key=plaintext,
                                 message="API key rotated. Store the new key now.")


@router.delete("/api-keys/{key_id}", response_model=APIKeyResponse)
async def revoke_api_key(
    key_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await org_service.revoke_api_key(
        db, ctx.organisation.id, key_id, ctx.actor_id, _client_ip(request)
    )


# ── Audit ─────────────────────────────────────────────────────────────────────

@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    pagination: PaginationParams = Depends(),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func
    q = select(AuditLog).where(AuditLog.organisation_id == ctx.organisation.id)
    q = q.order_by(AuditLog.created_at.desc())
    result = await db.execute(q.offset(pagination.offset).limit(pagination.page_size))
    return list(result.scalars().all())
