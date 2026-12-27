"""GHOST service: decoy environment lifecycle, session management, routing."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.exceptions import NotFoundError
from app.models.ghost import (
    DecoyEnvironment, DecoyProfile, DecoySession, RoutingPolicy, SessionActivity,
)
from app.schemas.ghost import (
    DecoyEnvironmentCreate, DecoyProfileCreate, RoutingPolicyCreate,
)


# ── Profiles ───────────────────────────────────────────────────────────────────

async def create_profile(
    db: AsyncSession, org_id: str, data: DecoyProfileCreate,
    actor_id: str, ip: str | None = None,
) -> DecoyProfile:
    profile = DecoyProfile(organisation_id=org_id, **data.model_dump())
    db.add(profile)
    await db.flush()
    await audit(db, "ghost.profile_created", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="decoy_profile", target_id=profile.id,
                ip_address=ip)
    return profile


async def get_profile(db: AsyncSession, org_id: str, profile_id: str) -> DecoyProfile:
    result = await db.execute(
        select(DecoyProfile).where(
            DecoyProfile.id == profile_id, DecoyProfile.organisation_id == org_id
        )
    )
    p = result.scalar_one_or_none()
    if not p:
        raise NotFoundError("Decoy profile not found.")
    return p


async def list_profiles(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
) -> tuple[list[DecoyProfile], int]:
    q = select(DecoyProfile).where(DecoyProfile.organisation_id == org_id)
    q = q.order_by(DecoyProfile.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


# ── Environments ───────────────────────────────────────────────────────────────

async def provision_environment(
    db: AsyncSession, org_id: str, data: DecoyEnvironmentCreate,
    actor_id: str, ip: str | None = None,
) -> DecoyEnvironment:
    profile = await get_profile(db, org_id, data.profile_id)

    from app.modules.nerve.provider import get_provider
    provider = get_provider()

    env = DecoyEnvironment(
        organisation_id=org_id,
        profile_id=data.profile_id,
        incident_id=data.incident_id,
        provider=provider.name,
        is_simulated=provider.is_simulated,
        status="provisioning",
    )
    db.add(env)
    await db.flush()

    # Dispatch provisioning to background job via ARQ worker queue
    from app.workers.ghost_worker import provision_environment_job
    from app.core.redis import get_redis
    try:
        import arq
        # ArqRedis requires a RedisSettings or pool, not a raw redis.asyncio client.
        # Build an ArqRedis pool from the configured REDIS_URL.
        from arq import create_pool as arq_create_pool
        from arq.connections import RedisSettings
        from app.core.config import settings as app_settings
        arq_pool = await arq_create_pool(RedisSettings.from_dsn(app_settings.REDIS_URL))
        await arq_pool.enqueue_job(
            "provision_environment_job",
            org_id, env.id, profile.id,
        )
        await arq_pool.aclose()
    except Exception:
        # Worker queue unavailable — inline provisioning will run in the route handler
        pass

    await audit(db, "ghost.environment_provisioning", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="decoy_environment", target_id=env.id,
                context={"profile_id": data.profile_id, "provider": provider.name},
                ip_address=ip)
    return env


async def get_environment(db: AsyncSession, org_id: str, env_id: str) -> DecoyEnvironment:
    result = await db.execute(
        select(DecoyEnvironment).where(
            DecoyEnvironment.id == env_id, DecoyEnvironment.organisation_id == org_id
        )
    )
    env = result.scalar_one_or_none()
    if not env:
        raise NotFoundError("Decoy environment not found.")
    return env


async def list_environments(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
    status: str | None = None,
) -> tuple[list[DecoyEnvironment], int]:
    q = select(DecoyEnvironment).where(DecoyEnvironment.organisation_id == org_id)
    if status:
        q = q.where(DecoyEnvironment.status == status)
    q = q.order_by(DecoyEnvironment.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def reset_environment(
    db: AsyncSession, org_id: str, env_id: str,
    actor_id: str, ip: str | None = None,
) -> DecoyEnvironment:
    env = await get_environment(db, org_id, env_id)
    env.status = "resetting"
    env.session_count = 0
    await db.flush()

    from app.modules.nerve.provider import get_provider
    provider = get_provider()
    if env.provider_resource_id:
        await provider.reset_machine(env.provider_resource_id)

    env.status = "running"
    await db.flush()

    await audit(db, "ghost.environment_reset", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="decoy_environment", target_id=env_id,
                ip_address=ip)
    return env


async def terminate_environment(
    db: AsyncSession, org_id: str, env_id: str,
    actor_id: str, reason: str = "user_requested", ip: str | None = None,
) -> DecoyEnvironment:
    env = await get_environment(db, org_id, env_id)

    from app.modules.nerve.provider import get_provider
    provider = get_provider()
    if env.provider_resource_id:
        await provider.terminate_machine(env.provider_resource_id)

    env.status = "terminated"
    env.terminated_at = datetime.now(timezone.utc)
    env.termination_reason = reason
    await db.flush()

    await audit(db, "ghost.environment_terminated", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="decoy_environment", target_id=env_id,
                context={"reason": reason}, ip_address=ip)
    return env


# ── Sessions ───────────────────────────────────────────────────────────────────

async def record_session(
    db: AsyncSession, org_id: str, env_id: str,
    source_ip: str, protocol: str,
    source_port: int | None = None, user_agent: str | None = None,
) -> DecoySession:
    env = await get_environment(db, org_id, env_id)
    session = DecoySession(
        organisation_id=org_id,
        environment_id=env_id,
        source_ip=source_ip,
        source_port=source_port,
        user_agent=user_agent,
        protocol=protocol,
    )
    db.add(session)
    env.session_count += 1
    await db.flush()
    return session


async def list_sessions(
    db: AsyncSession, org_id: str, env_id: str | None = None,
    offset: int = 0, limit: int = 20,
) -> tuple[list[DecoySession], int]:
    q = select(DecoySession).where(DecoySession.organisation_id == org_id)
    if env_id:
        q = q.where(DecoySession.environment_id == env_id)
    q = q.order_by(DecoySession.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def get_session(db: AsyncSession, org_id: str, session_id: str) -> DecoySession:
    result = await db.execute(
        select(DecoySession).where(
            DecoySession.id == session_id, DecoySession.organisation_id == org_id
        )
    )
    s = result.scalar_one_or_none()
    if not s:
        raise NotFoundError("Decoy session not found.")
    return s


async def get_session_activity(
    db: AsyncSession, org_id: str, session_id: str,
) -> list[SessionActivity]:
    await get_session(db, org_id, session_id)
    result = await db.execute(
        select(SessionActivity).where(
            SessionActivity.session_id == session_id,
            SessionActivity.organisation_id == org_id,
        ).order_by(SessionActivity.timestamp.asc())
    )
    return list(result.scalars().all())


# ── Routing policies ───────────────────────────────────────────────────────────

async def create_routing_policy(
    db: AsyncSession, org_id: str, data: RoutingPolicyCreate,
    actor_id: str, ip: str | None = None,
) -> RoutingPolicy:
    policy = RoutingPolicy(organisation_id=org_id, **data.model_dump())
    db.add(policy)
    await db.flush()
    await audit(db, "ghost.routing_policy_created", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="routing_policy", target_id=policy.id,
                ip_address=ip)
    return policy


async def evaluate_routing(
    db: AsyncSession, org_id: str, app_id: str, risk_score: float,
    source_ip: str | None = None,
) -> RoutingPolicy | None:
    """Return the highest-priority matching routing policy, or None."""
    result = await db.execute(
        select(RoutingPolicy).where(
            RoutingPolicy.organisation_id == org_id,
            RoutingPolicy.application_id == app_id,
            RoutingPolicy.is_active == True,
        ).order_by(RoutingPolicy.priority.asc())
    )
    for policy in result.scalars().all():
        conditions = policy.conditions or {}
        threshold = conditions.get("risk_score_threshold", 0.6)
        if risk_score >= threshold:
            return policy
    return None
