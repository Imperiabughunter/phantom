"""GHOST API routes: profiles, environments, sessions, routing policies, test gateway."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.decoys import SERVICES
from app.schemas.ghost import (
    DecoyEnvironmentCreate, DecoyEnvironmentResponse, DecoyProfileCreate,
    DecoyProfileResponse, DecoySessionResponse, RoutingPolicyCreate,
    RoutingPolicyResponse, SessionActivityResponse,
)
from app.services import ghost as ghost_service

router = APIRouter(prefix="/api/v1/ghost", tags=["ghost"])


def _ip(request: Request):
    return request.client.host if request.client else None


@router.post("/profiles", response_model=DecoyProfileResponse, status_code=201)
async def create_profile(
    data: DecoyProfileCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.create_profile(
        db, ctx.organisation.id, data, ctx.actor_id, _ip(request)
    )


@router.get("/profiles", response_model=dict)
async def list_profiles(
    pagination: PaginationParams = Depends(),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    profiles, total = await ghost_service.list_profiles(
        db, ctx.organisation.id, pagination.offset, pagination.page_size
    )
    return {
        "items": [DecoyProfileResponse.model_validate(p) for p in profiles],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/profiles/{profile_id}", response_model=DecoyProfileResponse)
async def get_profile(
    profile_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.get_profile(db, ctx.organisation.id, profile_id)


@router.post("/environments", response_model=DecoyEnvironmentResponse, status_code=201)
async def provision_environment(
    data: DecoyEnvironmentCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    env = await ghost_service.provision_environment(
        db, ctx.organisation.id, data, ctx.actor_id, _ip(request)
    )
    # Provisioned here and not in the worker, so the response reflects real provider state.
    profile = await ghost_service.get_profile(db, ctx.organisation.id, data.profile_id)
    from app.modules.nerve.provider import get_provider
    from app.models.nerve import InfrastructureOperation, InfrastructureResource
    from datetime import datetime, timezone
    provider = get_provider()
    result = await provider.create_machine(
        name=f"decoy-{env.id[:8]}",
        image=profile.os_image,
        resources=profile.resource_limits,
        purpose="decoy",
        service=SERVICES.get(profile.environment_type),
    )
    if result.status == "completed":
        env.provider_resource_id = result.resource_id
        ghost_service.apply_machine(
            env, profile, {**await provider.get_machine(result.resource_id), **result.metadata}
        )
        env.status = "running"
    else:
        env.status = "failed"
        env.provider_metadata = {"error": result.error}

    resource = None
    if result.status == "completed":
        resource = InfrastructureResource(
            organisation_id=ctx.organisation.id,
            provider=provider.name,
            is_simulated=provider.is_simulated,
            resource_type="machine",
            provider_id=result.resource_id,
            name=f"decoy-{env.id[:8]}",
            status="running",
            purpose="decoy",
            related_entity_id=env.id,
            related_entity_type="decoy_environment",
        )
        db.add(resource)

    op = InfrastructureOperation(
        organisation_id=ctx.organisation.id,
        resource_id=resource.id if resource else None,
        provider=provider.name,
        is_simulated=provider.is_simulated,
        operation="create_machine",
        status="completed" if result.status == "completed" else "failed",
        response_payload=result.to_dict(),
        error_message=result.error,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(op)
    await db.flush()

    # Publish real-time update
    from app.core.events import publish
    await publish(ctx.organisation.id, "environment.status_changed", {
        "environment_id": env.id,
        "status": env.status,
        "provider": provider.name,
        "is_simulated": provider.is_simulated,
    })

    return env


@router.get("/environments", response_model=dict)
async def list_environments(
    pagination: PaginationParams = Depends(),
    status: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    envs, total = await ghost_service.list_environments(
        db, ctx.organisation.id, pagination.offset, pagination.page_size, status
    )
    return {
        "items": [DecoyEnvironmentResponse.model_validate(e) for e in envs],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/environments/{environment_id}", response_model=DecoyEnvironmentResponse)
async def get_environment(
    environment_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.get_environment(db, ctx.organisation.id, environment_id)


@router.post("/environments/{environment_id}/reset", response_model=DecoyEnvironmentResponse)
async def reset_environment(
    environment_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.reset_environment(
        db, ctx.organisation.id, environment_id, ctx.actor_id, _ip(request)
    )


@router.post("/environments/{environment_id}/terminate", response_model=DecoyEnvironmentResponse)
async def terminate_environment(
    environment_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.terminate_environment(
        db, ctx.organisation.id, environment_id, ctx.actor_id, ip=_ip(request)
    )


@router.get("/sessions", response_model=dict)
async def list_sessions(
    pagination: PaginationParams = Depends(),
    environment_id: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    sessions, total = await ghost_service.list_sessions(
        db, ctx.organisation.id, environment_id,
        pagination.offset, pagination.page_size,
    )
    return {
        "items": [DecoySessionResponse.model_validate(s) for s in sessions],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/sessions/{session_id}", response_model=DecoySessionResponse)
async def get_session(
    session_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.get_session(db, ctx.organisation.id, session_id)


@router.get("/sessions/{session_id}/activity", response_model=list[SessionActivityResponse])
async def get_session_activity(
    session_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.get_session_activity(db, ctx.organisation.id, session_id)


@router.post("/routing-policies", response_model=RoutingPolicyResponse, status_code=201)
async def create_routing_policy(
    data: RoutingPolicyCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.create_routing_policy(
        db, ctx.organisation.id, data, ctx.actor_id, _ip(request)
    )


@router.get("/routing-policies", response_model=list[RoutingPolicyResponse])
async def list_routing_policies(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.ghost import RoutingPolicy
    result = await db.execute(
        select(RoutingPolicy).where(RoutingPolicy.organisation_id == ctx.organisation.id)
    )
    return list(result.scalars().all())
