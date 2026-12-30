"""GHOST API routes: profiles, environments, sessions, routing policies, test gateway."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.decoys import SERVICES
from app.models.ghost import DecoyFork, RoutingPolicy
from app.schemas.ghost import (
    DecoyEnvironmentCreate, DecoyEnvironmentResponse, DecoyForkResponse,
    DecoyProfileCreate, DecoyProfileResponse, DecoySessionResponse,
    RoutingPolicyCreate, RoutingPolicyResponse, SessionActivityResponse,
)
from app.services import ghost as ghost_service

router = APIRouter(prefix="/api/v1/ghost", tags=["ghost"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ── Profiles ───────────────────────────────────────────────────────────────────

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


# ── Environments ───────────────────────────────────────────────────────────────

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
    profile = await ghost_service.get_profile(db, ctx.organisation.id, data.profile_id)

    from app.modules.nerve.provider import get_provider
    from app.models.nerve import InfrastructureOperation, InfrastructureResource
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
        env.provider_metadata = {**(env.provider_metadata or {}), "error": result.error}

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

    # Phase 1: when PHANTOM_DECOY_FORK is on and this environment type is eligible,
    # capture the template point once now that the service is confirmed running.
    # This happens after provisioning so the point contains a fully-booted decoy.
    # Never done inside /check (Rule 5).
    if (env.status == "running"
            and settings.PHANTOM_DECOY_FORK
            and profile.environment_type in ghost_service._FORK_ELIGIBLE):
        point_name = f"template-{env.id[:8]}"
        snap_result = await provider.create_snapshot(env.provider_resource_id, point_name)
        if snap_result.status == "completed" and snap_result.resource_id:
            env.template_point_id = snap_result.resource_id
            await db.flush()
            # Pre-fill the fork pool in the background (best-effort).
            try:
                await ghost_service.fill_fork_pool(db, env, profile)
            except Exception:
                pass  # pool will be refilled on the next request

    from app.core.events import publish
    await publish(ctx.organisation.id, "environment.status_changed", {
        "environment_id": env.id,
        "status": env.status,
        "provider": provider.name,
        "is_simulated": provider.is_simulated,
        "template_point_id": env.template_point_id,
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
    env = await ghost_service.reset_environment(
        db, ctx.organisation.id, environment_id, ctx.actor_id, _ip(request)
    )

    # Re-capture the template point on the freshly-reset machine so fork mode
    # continues to work after a reset.  Mirrors what provisioning does.
    if (env.status == "running"
            and settings.PHANTOM_DECOY_FORK
            and env.template_point_id is None):
        profile = await ghost_service.get_profile(db, ctx.organisation.id, env.profile_id)
        if profile.environment_type in ghost_service._FORK_ELIGIBLE:
            from app.modules.nerve.provider import get_provider
            provider = get_provider()
            point_name = f"template-{env.id[:8]}"
            snap_result = await provider.create_snapshot(env.provider_resource_id, point_name)
            if snap_result.status == "completed" and snap_result.resource_id:
                env.template_point_id = snap_result.resource_id
                await db.flush()
                try:
                    await ghost_service.fill_fork_pool(db, env, profile)
                except Exception:
                    pass

    return env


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


# ── Fork management ────────────────────────────────────────────────────────────

@router.get("/environments/{environment_id}/forks", response_model=list[DecoyForkResponse])
async def list_forks(
    environment_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """List all fork records for an environment (admin view)."""
    # Verify the environment belongs to this org.
    await ghost_service.get_environment(db, ctx.organisation.id, environment_id)
    result = await db.execute(
        select(DecoyFork)
        .where(
            DecoyFork.environment_id == environment_id,
            DecoyFork.organisation_id == ctx.organisation.id,
        )
        .order_by(DecoyFork.created_at.desc())
    )
    return [DecoyForkResponse.model_validate(f) for f in result.scalars().all()]


# ── Sessions ───────────────────────────────────────────────────────────────────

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

    # Enrich sessions with fork capture status when available.
    items = []
    for s in sessions:
        resp = DecoySessionResponse.from_session(s)
        fork_id = s.extra_metadata.get("fork_id")
        if fork_id:
            fork = (await db.execute(
                select(DecoyFork).where(DecoyFork.id == fork_id)
            )).scalar_one_or_none()
            if fork:
                resp.fork_evidence_id = fork.evidence_id
                resp.fork_capture_status = fork.status
        items.append(resp)

    return {
        "items": items,
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/sessions/{session_id}", response_model=DecoySessionResponse)
async def get_session(
    session_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    s = await ghost_service.get_session(db, ctx.organisation.id, session_id)
    resp = DecoySessionResponse.from_session(s)
    fork_id = s.extra_metadata.get("fork_id")
    if fork_id:
        fork = (await db.execute(
            select(DecoyFork).where(DecoyFork.id == fork_id)
        )).scalar_one_or_none()
        if fork:
            resp.fork_evidence_id = fork.evidence_id
            resp.fork_capture_status = fork.status
    return resp


@router.get("/sessions/{session_id}/activity", response_model=list[SessionActivityResponse])
async def get_session_activity(
    session_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await ghost_service.get_session_activity(db, ctx.organisation.id, session_id)


@router.post("/sessions/{session_id}/capture")
async def capture_session(
    session_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Capture the fork attached to this session on demand.

    Safe to call multiple times — returns immediately if already captured.
    Has no effect when PHANTOM_DECOY_FORK is off or the session has no fork.
    Never creates a machine (Rule 5 applies here too).
    """
    result = await ghost_service.capture_session(
        db, ctx.organisation.id, session_id, ctx.actor_id
    )
    return result


# ── Routing policies ───────────────────────────────────────────────────────────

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
    result = await db.execute(
        select(RoutingPolicy).where(RoutingPolicy.organisation_id == ctx.organisation.id)
    )
    return list(result.scalars().all())
