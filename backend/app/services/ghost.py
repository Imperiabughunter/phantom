"""GHOST service: decoy environment lifecycle, session management, routing."""
from __future__ import annotations

import ipaddress
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.exceptions import InfrastructureError, NotFoundError
from app.models.ghost import (
    DecoyEnvironment, DecoyProfile, DecoySession, RoutingPolicy, SessionActivity,
)
from app.decoys import SERVICES, SSH_LOG
from app.models.mixins import utcnow
from app.models.nerve import InfrastructureResource
from app.schemas.ghost import (
    DecoyEnvironmentCreate, DecoyProfileCreate, RoutingPolicyCreate,
)

logger = logging.getLogger("phantom.ghost")

# An address stays in the decoy until it has been quiet for this long.
# ponytail: by address, so everyone behind one NAT goes along; set a cookie at the gateway if that hurts.
SESSION_IDLE = timedelta(minutes=30)
MAX_ACTIVITY = 1000


def apply_machine(env: DecoyEnvironment, profile: DecoyProfile, machine: dict[str, Any]) -> None:
    """Writes on the environment where its new machine is reached."""
    service = SERVICES.get(profile.environment_type)
    env.ip_address = machine.get("ip")
    env.exposed_ports = profile.exposed_services if not service else [
        {"port": service.port, "protocol": service.protocol,
         **({"address": machine["address"]} if machine.get("address") else {})}
    ]
    env.provider_metadata = {"since": utcnow().isoformat()}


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


async def _close(db: AsyncSession, env: DecoyEnvironment) -> None:
    """Saves what is still in a decoy that is about to go, and ends its sessions."""
    if env.status == "running" and is_ssh(env):
        try:
            await collect_ssh(db, env)
        except InfrastructureError as exc:
            logger.warning("The last of the SSH log of decoy %s is lost: %s", env.id, exc)
    await end_sessions(db, env.id)


async def reset_environment(
    db: AsyncSession, org_id: str, env_id: str,
    actor_id: str, ip: str | None = None,
) -> DecoyEnvironment:
    env = await get_environment(db, org_id, env_id)
    profile = await get_profile(db, org_id, env.profile_id)
    await _close(db, env)
    env.status = "resetting"
    env.session_count = 0
    await db.flush()

    from app.modules.nerve.provider import get_provider
    provider = get_provider()
    env.status = "running"
    if env.provider_resource_id:
        old_id = env.provider_resource_id
        result = await provider.reset_machine(old_id, SERVICES.get(profile.environment_type))
        if result.status == "completed":
            env.provider_resource_id = result.resource_id
            apply_machine(env, profile, {**await provider.get_machine(result.resource_id), **result.metadata})
            await db.execute(
                update(InfrastructureResource)
                .where(InfrastructureResource.organisation_id == org_id,
                       InfrastructureResource.provider_id == old_id)
                .values(provider_id=result.resource_id)
            )
        else:
            env.status = "failed"
            env.provider_metadata = {"error": result.error}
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
    await _close(db, env)

    from app.modules.nerve.provider import get_provider
    provider = get_provider()
    now = datetime.now(timezone.utc)
    if env.provider_resource_id:
        result = await provider.terminate_machine(env.provider_resource_id)
        if result.status != "completed":
            raise InfrastructureError(f"The decoy may still be running: {result.error}")
        await db.execute(
            update(InfrastructureResource)
            .where(InfrastructureResource.organisation_id == org_id,
                   InfrastructureResource.provider_id == env.provider_resource_id)
            .values(status="terminated", terminated_at=now)
        )

    env.status = "terminated"
    env.terminated_at = now
    env.termination_reason = reason
    await db.flush()

    await audit(db, "ghost.environment_terminated", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="decoy_environment", target_id=env_id,
                context={"reason": reason}, ip_address=ip)
    return env


# ── Sessions ───────────────────────────────────────────────────────────────────

def _text(value: Any, limit: int = 2000) -> Any:
    """What an attacker sent, short enough to keep and without the NUL that Postgres refuses."""
    return value if value is None or isinstance(value, (int, float)) else str(value).replace("\0", "\ufffd")[:limit]


async def active_session(
    db: AsyncSession, org_id: str, source_ip: str, protocol: str,
    env_id: str | None = None, app_id: str | None = None,
) -> tuple[DecoySession, DecoyEnvironment] | None:
    """The session this address has in a decoy that still runs."""
    q = select(DecoySession, DecoyEnvironment).join(
        DecoyEnvironment, DecoyEnvironment.id == DecoySession.environment_id
    ).where(
        DecoySession.organisation_id == org_id, DecoySession.source_ip == source_ip,
        DecoySession.protocol == protocol, DecoySession.status == "active",
        DecoySession.updated_at >= utcnow() - SESSION_IDLE,
        DecoyEnvironment.status == "running",
    ).order_by(DecoySession.created_at.desc())
    if env_id:
        q = q.where(DecoySession.environment_id == env_id)
    for session, env in (await db.execute(q)).all():
        if app_id is None or session.extra_metadata.get("application_id") == app_id:
            return session, env
    return None


async def open_session(
    db: AsyncSession, env: DecoyEnvironment, source_ip: str, protocol: str,
    user_agent: str | None = None, app_id: str | None = None,
) -> DecoySession:
    """The address's running session in this decoy, or a new one."""
    found = await active_session(db, env.organisation_id, source_ip, protocol, env.id, app_id)
    if found:
        return found[0]
    session = DecoySession(
        organisation_id=env.organisation_id, environment_id=env.id, source_ip=source_ip,
        user_agent=_text(user_agent, 500), protocol=protocol,
        extra_metadata={"application_id": app_id} if app_id else {},
    )
    db.add(session)
    env.session_count += 1
    await db.flush()
    from app.core.events import publish
    await publish(env.organisation_id, "decoy.session_started", {
        "session_id": session.id, "environment_id": env.id, "source_ip": source_ip, "protocol": protocol,
    })
    return session


async def record_activity(
    db: AsyncSession, session: DecoySession, activity_type: str, details: dict[str, Any],
    timestamp: datetime | None = None,
) -> None:
    """Counts every action, and keeps the first MAX_ACTIVITY so that a flood does not fill the disk."""
    count = (await db.execute(
        update(DecoySession).where(DecoySession.id == session.id)
        .values(activity_count=DecoySession.activity_count + 1, updated_at=utcnow())
        .returning(DecoySession.activity_count)
        .execution_options(synchronize_session=False)
    )).scalar_one()
    if count <= MAX_ACTIVITY:
        db.add(SessionActivity(
            session_id=session.id, organisation_id=session.organisation_id, activity_type=activity_type,
            details={key: _text(value) for key, value in details.items() if value is not None},
            timestamp=timestamp or utcnow(),
        ))
    await db.flush()


async def end_sessions(db: AsyncSession, env_id: str | None = None) -> int:
    """Ends every session in a decoy, or without one those that went quiet."""
    q = select(DecoySession).where(DecoySession.status == "active")
    q = q.where(DecoySession.environment_id == env_id) if env_id else \
        q.where(DecoySession.updated_at < utcnow() - SESSION_IDLE)
    sessions = (await db.execute(q.execution_options(populate_existing=True))).scalars().all()
    for session in sessions:
        session.status, session.ended_at = "ended", session.updated_at
        session.duration_seconds = int((session.updated_at - session.created_at).total_seconds())
    await db.flush()
    return len(sessions)


SSH_EVENTS = {
    "cowrie.login.failed": ("login_attempt", ("username", "password")),
    "cowrie.login.success": ("login_attempt", ("username", "password")),
    "cowrie.command.input": ("ssh_command", ("input",)),
    "cowrie.session.file_download": ("file_access", ("url", "shasum")),
    "cowrie.session.file_upload": ("file_access", ("filename", "shasum")),
}


async def collect_ssh(db: AsyncSession, env: DecoyEnvironment) -> int:
    """Takes over what an SSH decoy logged since the last time. The log comes out of the decoy: trust none of it."""
    from app.modules.nerve.provider import MAX_ANSWER, get_provider
    state = dict(env.provider_metadata or {})
    offset = state.get("ssh_log_offset", 0)
    raw = await get_provider().read_file(env.provider_resource_id, SSH_LOG, offset)
    whole = raw[:raw.rfind(b"\n") + 1] or (raw if len(raw) >= MAX_ANSWER else b"")
    recorded = 0
    for line in whole.splitlines():
        try:
            event = json.loads(line)
            kind, fields = SSH_EVENTS[event["eventid"]]
            when = datetime.fromisoformat(event["timestamp"])
            source_ip = str(ipaddress.ip_address(event["src_ip"]))
            if when < datetime.fromisoformat(state["since"]):
                continue
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
        session = await open_session(db, env, source_ip, "ssh")
        details = {name: event.get(name) for name in fields}
        if kind == "login_attempt":
            details["success"] = event["eventid"].endswith("success")
        await record_activity(db, session, kind, details, min(when, utcnow()))
        recorded += 1
    env.provider_metadata = {**state, "ssh_log_offset": offset + len(whole)}
    await db.flush()
    return recorded


def is_ssh(env: DecoyEnvironment) -> bool:
    return any(p.get("protocol") == "ssh" for p in env.exposed_ports or []) and "since" in (env.provider_metadata or {})


def http_port(env: DecoyEnvironment) -> int | None:
    return next((p["port"] for p in env.exposed_ports or [] if p.get("protocol") == "http" and "port" in p), None)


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


async def find_decoy(
    db: AsyncSession, org_id: str, app_id: str, source_ip: str | None, risk_score: float,
) -> tuple[RoutingPolicy | None, DecoyEnvironment | None]:
    """The first policy that wants this request diverted, and the running decoy it goes to."""
    result = await db.execute(
        select(RoutingPolicy).where(
            RoutingPolicy.organisation_id == org_id,
            RoutingPolicy.application_id == app_id,
            RoutingPolicy.is_active == True,
        ).order_by(RoutingPolicy.priority.asc())
    )
    for policy in result.scalars().all():
        conditions = policy.conditions or {}
        if risk_score < conditions.get("risk_score_threshold", 0.6):
            continue
        if not _in_ranges(source_ip, conditions.get("source_ip_ranges")):
            continue
        env = (await db.execute(
            select(DecoyEnvironment).where(
                DecoyEnvironment.organisation_id == org_id,
                DecoyEnvironment.profile_id == policy.decoy_profile_id,
                DecoyEnvironment.status == "running",
            ).order_by(DecoyEnvironment.created_at.desc()).limit(1)
        )).scalars().first()
        return policy, env
    return None, None


def _in_ranges(source_ip: str | None, ranges: list[str] | None) -> bool:
    if not ranges:
        return True
    try:
        address = ipaddress.ip_address(source_ip or "")
        return any(address in ipaddress.ip_network(one, strict=False) for one in ranges)
    except ValueError:
        return False  # a rule that cannot be read diverts nobody
