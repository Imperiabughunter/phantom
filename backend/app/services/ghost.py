"""GHOST service: decoy environment lifecycle, session management, routing."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import settings
from app.core.exceptions import InfrastructureError, NotFoundError
from app.models.ghost import (
    DecoyEnvironment, DecoyFork, DecoyProfile, DecoySession, RoutingPolicy, SessionActivity,
)
from app.decoys import SERVICES, SSH_LOG
from app.models.mixins import utcnow
from app.models.nerve import InfrastructureResource
from app.schemas.ghost import (
    DecoyEnvironmentCreate, DecoyProfileCreate, RoutingPolicyCreate,
)

logger = logging.getLogger("phantom.ghost")

# Environment types eligible for fork mode (SSH is left unchanged).
_FORK_ELIGIBLE = {"web_app", "api_server"}


def _session_idle() -> timedelta:
    """Session idle window, read from DECOY_SESSION_IDLE_MINUTES in .env each call.

    Call this function everywhere the idle window is needed.  Do not cache the result
    so that changes to .env (or monkeypatching in tests) take effect immediately.
    """
    return timedelta(minutes=settings.DECOY_SESSION_IDLE_MINUTES)


def apply_machine(env: DecoyEnvironment, profile: DecoyProfile, machine: dict[str, Any]) -> None:
    """Write the new machine's reachability onto the environment.

    Merges into provider_metadata instead of replacing it, so any keys already
    written (e.g. template_point_id, fork pool state) are preserved.
    """
    service = SERVICES.get(profile.environment_type)
    env.ip_address = machine.get("ip")
    env.exposed_ports = profile.exposed_services if not service else [
        {"port": service.port, "protocol": service.protocol,
         **({"address": machine["address"]} if machine.get("address") else {})}
    ]
    # Merge, so other keys are preserved, but drop what described the previous machine.
    kept = {k: v for k, v in (env.provider_metadata or {}).items()
            if k not in ("ssh_log_offset", "snapshot_id", "error")}
    env.provider_metadata = {**kept, "since": utcnow().isoformat()}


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


# ── Fork pool ──────────────────────────────────────────────────────────────────

def _fork_enabled(profile: DecoyProfile) -> bool:
    """True when forking is active for this profile type."""
    return bool(settings.PHANTOM_DECOY_FORK) and profile.environment_type in _FORK_ELIGIBLE


async def _live_fork_count(db: AsyncSession, env_id: str) -> int:
    """Count of forks whose machine is still running (not terminated or capture_failed).

    capture_failed forks have their machine terminated — they must not count
    against the live cap or new forks would never be provisioned after failures.
    """
    return (await db.execute(
        select(func.count()).select_from(DecoyFork).where(
            DecoyFork.environment_id == env_id,
            DecoyFork.status.notin_(["terminated", "capture_failed"]),
        )
    )).scalar_one()


async def _provision_fork(
    db: AsyncSession, env: DecoyEnvironment, profile: DecoyProfile,
) -> DecoyFork | None:
    """Create one fork machine from the template point and register it in the pool.

    Returns the new DecoyFork on success, None on any failure.  Failures are logged
    but never raised — the caller falls back to the shared environment.
    """
    if not env.template_point_id:
        logger.warning("Fork requested for env %s but no template_point_id set", env.id)
        return None

    total = await _live_fork_count(db, env.id)
    if total >= settings.DECOY_FORK_MAX:
        logger.debug("Fork cap %d reached for env %s", settings.DECOY_FORK_MAX, env.id)
        return None

    from app.modules.nerve.provider import get_provider
    provider = get_provider()
    service = SERVICES.get(profile.environment_type)
    name = f"fork-{env.id[:8]}-{total}"

    result = await provider.fork_machine(env.template_point_id, name, service)
    if result.status != "completed" or not result.resource_id:
        logger.warning("Fork machine creation failed for env %s: %s", env.id, result.error)
        return None

    fork = DecoyFork(
        organisation_id=env.organisation_id,
        environment_id=env.id,
        machine_id=result.resource_id,
        template_point_id=env.template_point_id,
        status="ready",
        is_simulated=provider.is_simulated,
    )
    db.add(fork)
    await db.flush()
    logger.debug("Fork %s created for env %s (machine %s)", fork.id, env.id, fork.machine_id)
    return fork


async def fill_fork_pool(
    db: AsyncSession, env: DecoyEnvironment, profile: DecoyProfile,
) -> int:
    """Ensure the pool has at least DECOY_FORK_POOL_SIZE ready forks.

    Returns the number of forks actually created in this call.
    """
    if not _fork_enabled(profile):
        return 0

    ready = (await db.execute(
        select(func.count()).select_from(DecoyFork).where(
            DecoyFork.environment_id == env.id,
            DecoyFork.status == "ready",
        )
    )).scalar_one()

    created = 0
    while ready + created < settings.DECOY_FORK_POOL_SIZE:
        fork = await _provision_fork(db, env, profile)
        if fork is None:
            break
        created += 1
    return created


async def claim_fork(
    db: AsyncSession, env: DecoyEnvironment, session: DecoySession,
) -> DecoyFork | None:
    """Atomically assign a ready pool fork to this session.

    Uses SELECT … FOR UPDATE SKIP LOCKED on PostgreSQL so two concurrent requests
    cannot claim the same fork.  On SQLite (tests) the advisory lock is omitted
    because SQLite does not support it; the test runner is single-threaded so
    race conditions do not occur there.

    Returns None if the pool is empty — caller uses the shared environment instead.
    """
    base_q = (
        select(DecoyFork)
        .where(
            DecoyFork.environment_id == env.id,
            DecoyFork.status == "ready",
        )
        .order_by(DecoyFork.created_at.asc())
        .limit(1)
    )
    # Try the advisory lock first (required on PostgreSQL for safe concurrency).
    # SQLite (tests) doesn't support it, so fall back to a plain SELECT.
    try:
        result = await db.execute(base_q.with_for_update(skip_locked=True))
    except Exception:
        result = await db.execute(base_q)

    fork = result.scalar_one_or_none()
    if fork is None:
        return None

    fork.status = "claimed"
    fork.session_id = session.id
    await db.flush()
    # Associate the session with its fork machine.
    session.extra_metadata = {
        **session.extra_metadata,
        "fork_machine_id": fork.machine_id,
        "fork_id": fork.id,
    }
    await db.flush()
    logger.debug("Fork %s claimed by session %s", fork.id, session.id)
    return fork


async def _capture_fork(
    db: AsyncSession, fork: DecoyFork, session: DecoySession,
    env: DecoyEnvironment,
) -> bool:
    """Capture the fork to a Virtax point and store a Vault evidence record.

    Returns True on success, False on failure.  On failure the fork is marked
    capture_failed and kept within the cap for manual review; a failed capture
    is never reported as successful.

    The Vault record's file content is a JSON manifest.  Its SHA-256 hash
    proves the manifest and the session activity log are unchanged.  It does
    NOT hash the point's memory or disk — that is Virtax's responsibility.
    """
    from app.modules.nerve.provider import get_provider
    from app.services.vault import store_evidence
    from app.schemas.vault import EvidenceCreate

    provider = get_provider()
    now = utcnow()
    fork.capture_started_at = now
    await db.flush()

    # Build the activity log digest used in the manifest.
    activities = (await db.execute(
        select(SessionActivity).where(
            SessionActivity.session_id == session.id
        ).order_by(SessionActivity.timestamp.asc())
    )).scalars().all()
    log_lines = [
        json.dumps({"type": a.activity_type, "ts": a.timestamp.isoformat(),
                    "details": a.details}, sort_keys=True)
        for a in activities
    ]
    activity_log_text = "\n".join(log_lines)
    activity_sha256 = hashlib.sha256(activity_log_text.encode()).hexdigest()

    point_name = f"evidence-{session.id[:8]}-{now.strftime('%Y%m%dT%H%M%S')}"
    result = await provider.create_snapshot(fork.machine_id, point_name)

    if result.status != "completed" or not result.resource_id:
        fork.status = "capture_failed"
        fork.capture_error = result.error or "create_snapshot returned no resource_id"
        fork.capture_completed_at = utcnow()
        await db.flush()
        logger.warning("Capture failed for fork %s / session %s: %s",
                       fork.id, session.id, fork.capture_error)
        return False

    evidence_point_id = result.resource_id
    fork.evidence_point_id = evidence_point_id

    # Build the manifest that becomes the Vault file content.
    manifest = {
        "schema": "phantom-decoy-capture-v1",
        "point_id": evidence_point_id,
        "template_point_id": fork.template_point_id,
        "fork_machine_id": fork.machine_id,
        "session_id": session.id,
        "environment_id": env.id,
        "organisation_id": env.organisation_id,
        "source_ip": session.source_ip,
        "captured_at_utc": now.isoformat(),
        "activity_count": session.activity_count,
        "activity_log_sha256": activity_sha256,
        "is_simulated": provider.is_simulated,
        "note": (
            "The SHA-256 stored in Vault hashes this manifest and the activity log above. "
            "It proves the manifest and log are unchanged. It does not hash the point's "
            "memory or disk — that integrity is Virtax's responsibility."
        ),
    }
    # Attach known investigation / incident ids if available.
    if session.investigation_id:
        manifest["investigation_id"] = session.investigation_id

    manifest_bytes = json.dumps(manifest, indent=2, sort_keys=True).encode()

    investigation_id: str | None = session.investigation_id
    incident_id: str | None = env.incident_id

    ev = await store_evidence(
        db,
        org_id=env.organisation_id,
        data=EvidenceCreate(
            evidence_type="custom",
            title=f"Decoy fork capture — session {session.id[:8]} / {session.source_ip}",
            description=(
                f"Virtax point {evidence_point_id} captured from fork machine "
                f"{fork.machine_id} at end of session {session.id}."
            ),
            source="phantom-ghost-fork",
            collection_method="automatic",
            investigation_id=investigation_id,
            incident_id=incident_id,
            metadata={
                "point_id": evidence_point_id,
                "fork_id": fork.id,
                "session_id": session.id,
                "environment_id": env.id,
            },
            tags=["decoy-capture", "fork", env.organisation_id],
        ),
        actor_id="system",
        actor_type="system",
        file_content=manifest_bytes,
    )

    fork.evidence_id = ev.id
    fork.status = "captured"
    fork.capture_completed_at = utcnow()
    await db.flush()

    capture_ms = (fork.capture_completed_at - fork.capture_started_at).total_seconds() * 1000
    logger.info(
        "Fork %s captured: point=%s evidence=%s session=%s capture_ms=%.0f",
        fork.id, evidence_point_id, ev.id, session.id, capture_ms,
    )

    # Publish real-time update.
    from app.core.events import publish
    await publish(env.organisation_id, "decoy.fork_captured", {
        "fork_id": fork.id,
        "session_id": session.id,
        "evidence_id": ev.id,
        "environment_id": env.id,
        "capture_ms": round(capture_ms),
    })
    return True


async def _terminate_fork(
    db: AsyncSession, fork: DecoyFork,
) -> None:
    """Remove the fork machine from the provider, then update the DB record.

    If capture failed, the status stays as capture_failed so the audit trail
    is preserved.  The machine is still removed to avoid leaking VMs.
    For all other statuses the record is marked terminated.
    """
    if fork.status == "terminated":
        return
    from app.modules.nerve.provider import get_provider
    provider = get_provider()
    result = await provider.terminate_machine(fork.machine_id)
    if result.status != "completed":
        # It may still be running: leave the status so that a later cleanup tries again.
        logger.warning("Could not terminate fork machine %s: %s",
                       fork.machine_id, result.error)
        return
    # Preserve capture_failed for audit — only transition other statuses to terminated.
    if fork.status != "capture_failed":
        fork.status = "terminated"
    await db.flush()


async def capture_session(
    db: AsyncSession, org_id: str, session_id: str,
    actor_id: str,
) -> dict[str, Any]:
    """Public entry point for POST /ghost/sessions/{session_id}/capture.

    Finds the fork claimed by this session, captures it, returns a summary.
    Returns an error dict (not an exception) when no fork is attached or
    capture has already been done.
    """
    session = await get_session(db, org_id, session_id)
    fork_id = session.extra_metadata.get("fork_id")
    if not fork_id:
        return {"captured": False, "reason": "Session has no attached fork (flag off or pool was empty)."}

    result = await db.execute(
        select(DecoyFork).where(
            DecoyFork.id == fork_id,
            DecoyFork.organisation_id == org_id,
        )
    )
    fork = result.scalar_one_or_none()
    if not fork:
        return {"captured": False, "reason": "Fork record not found."}
    if fork.status == "captured":
        return {"captured": True, "already_done": True, "evidence_id": fork.evidence_id}
    if fork.status == "terminated":
        return {"captured": False, "reason": "Fork has already been terminated."}
    if fork.status == "capture_failed":
        return {"captured": False, "reason": "Previous capture attempt failed.", "error": fork.capture_error}

    env = (await db.execute(
        select(DecoyEnvironment).where(DecoyEnvironment.id == fork.environment_id)
    )).scalar_one_or_none()
    if not env:
        return {"captured": False, "reason": "Environment not found."}

    ok = await _capture_fork(db, fork, session, env)
    await audit(db, "ghost.fork_captured_on_demand", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="decoy_fork", target_id=fork.id,
                context={"session_id": session_id, "success": ok})
    if ok:
        return {"captured": True, "evidence_id": fork.evidence_id,
                "point_id": fork.evidence_point_id}
    return {"captured": False, "reason": "Capture failed.", "error": fork.capture_error}


async def _close_session_fork(
    db: AsyncSession, session: DecoySession, env: DecoyEnvironment,
) -> None:
    """Before removing a fork, capture it if it has activity, then terminate it.

    Also clears the Redis divert key so the address is not held in the decoy
    for the remainder of the idle window after capture.
    """
    fork_id = session.extra_metadata.get("fork_id")
    if not fork_id:
        return
    result = await db.execute(
        select(DecoyFork).where(DecoyFork.id == fork_id)
    )
    fork = result.scalar_one_or_none()
    if not fork:
        return
    # Already fully handled.
    if fork.status == "terminated":
        return

    # Only capture forks that the attacker actually used, and only once.
    if session.activity_count > 0 and fork.status not in ("captured", "capture_failed"):
        await _capture_fork(db, fork, session, env)

    # Capturing leaves the machine running, so remove it whatever the outcome
    # (_terminate_fork keeps the capture_failed status for the audit trail).
    await _terminate_fork(db, fork)

    # Clear Redis so the address can be re-evaluated immediately.
    await _clear_divert_key(session)


async def _close(db: AsyncSession, env: DecoyEnvironment) -> None:
    """Saves what is still in a decoy that is about to go, and ends its sessions."""
    if env.status == "running" and is_ssh(env):
        try:
            await collect_ssh(db, env)
        except InfrastructureError as exc:
            logger.warning("The last of the SSH log of decoy %s is lost: %s", env.id, exc)

    # Capture and terminate all forks that belong to active sessions.
    if settings.PHANTOM_DECOY_FORK:
        active_sessions = (await db.execute(
            select(DecoySession).where(
                DecoySession.environment_id == env.id,
                DecoySession.status == "active",
            )
        )).scalars().all()
        for session in active_sessions:
            try:
                await _close_session_fork(db, session, env)
            except Exception as exc:
                logger.exception("Error closing fork for session %s: %s", session.id, exc)

        # Terminate any remaining ready/claimed forks (pool cleanup).
        # capture_failed forks have already had their machine terminated — skip them.
        remaining = (await db.execute(
            select(DecoyFork).where(
                DecoyFork.environment_id == env.id,
                DecoyFork.status.notin_(["terminated", "capture_failed"]),
            )
        )).scalars().all()
        for fork in remaining:
            await _terminate_fork(db, fork)

    await end_sessions(db, env.id)


async def _cleanup_template_point(
    db: AsyncSession, env: DecoyEnvironment,
) -> None:
    """Delete the template point when it is safe to do so.

    Safe means: no ready/claimed forks still depend on it as their source.
    Evidence points (fork.evidence_point_id) are NEVER deleted here — they must
    remain in Virtax as long as the Vault evidence record exists.
    The template point and evidence points are always different ids; this only
    deletes the template (clean-state capture taken at provisioning time).
    """
    if not env.template_point_id:
        return

    # Do not delete if any active fork still exists (ready or claimed means the
    # machine was started from this point and may still be in use).
    active_forks = (await db.execute(
        select(func.count()).select_from(DecoyFork).where(
            DecoyFork.environment_id == env.id,
            DecoyFork.status.in_(["ready", "claimed"]),
        )
    )).scalar_one()

    if active_forks > 0:
        logger.info(
            "Template point %s not deleted: %d active fork(s) still depend on it",
            env.template_point_id, active_forks,
        )
        return

    from app.modules.nerve.provider import get_provider
    provider = get_provider()
    result = await provider.delete_point(env.template_point_id)
    if result.status == "completed":
        logger.debug("Template point %s deleted for env %s", env.template_point_id, env.id)
    else:
        logger.warning("Could not delete template point %s: %s",
                       env.template_point_id, result.error)


async def _preserve(db: AsyncSession, env: DecoyEnvironment, actor_id: str, reason: str) -> None:
    """Keeps a visited decoy as evidence, memory and disk, right before it is wiped.

    The snapshot stays in the cluster. VAULT seals the record of it with a hash: which snapshot, and
    everything that was recorded in the decoy. A failed snapshot does not keep the decoy alive: ending
    it matters more, and what the attacker did is in the database already.
    """
    profile = await get_profile(db, env.organisation_id, env.profile_id)
    state = env.provider_metadata or {}
    if (profile.cleanup_policy != "snapshot" or env.status != "running" or not env.session_count
            or not env.provider_resource_id or state.get("snapshot_id")):
        return

    # Sessions of before a reset are in the record of that reset, and whoever had a fork
    # was never on this machine: _capture_fork keeps that evidence.
    since = datetime.fromisoformat(state["since"]) if state.get("since") else env.created_at
    sessions = [s for s in (await db.execute(
        select(DecoySession).where(DecoySession.environment_id == env.id, DecoySession.created_at >= since)
        .order_by(DecoySession.created_at)
    )).scalars() if not s.extra_metadata.get("fork_id")]
    if not sessions:
        return

    from app.modules.nerve.provider import get_provider
    from app.schemas.vault import EvidenceCreate
    from app.services.vault import store_evidence
    result = await get_provider().create_snapshot(env.provider_resource_id, f"evidence-{env.id[:8]}")
    if result.status != "completed":
        logger.error("No snapshot of decoy %s: %s", env.id, result.error)
        await audit(db, "ghost.snapshot_failed", actor_type="system", actor_id=actor_id,
                    organisation_id=env.organisation_id, target_type="decoy_environment", target_id=env.id,
                    context={"error": result.error})
        return
    env.provider_metadata = {**state, "snapshot_id": result.resource_id}

    activity: dict[str, list] = {s.id: [] for s in sessions}
    for a in (await db.execute(
        select(SessionActivity).where(SessionActivity.session_id.in_(activity)).order_by(SessionActivity.timestamp)
    )).scalars():
        activity[a.session_id].append({"at": a.timestamp, "type": a.activity_type, "details": a.details})
    facts = {
        "snapshot_id": result.resource_id, "machine_id": env.provider_resource_id, "environment_id": env.id,
        "provider": env.provider, "is_simulated": env.is_simulated, "reason": reason,
    }
    record = {**facts, "taken_at": utcnow(), "sessions": [
        {"id": s.id, "source_ip": s.source_ip, "protocol": s.protocol, "started_at": s.created_at,
         "activity_count": s.activity_count, "activity": activity[s.id]} for s in sessions
    ]}
    await store_evidence(
        db, env.organisation_id,
        EvidenceCreate(
            evidence_type="snapshot", source="GHOST", collection_method="automatic", incident_id=env.incident_id,
            title=f"{'[SIMULATED] ' if env.is_simulated else ''}Decoy snapshot: {profile.name}",
            description="The decoy's memory and disk, kept in the cluster as they were right before it was wiped. "
                        "The hash seals the record of the snapshot and of what was recorded in the decoy.",
            metadata=facts,
        ),
        actor_id, "system", json.dumps(record, default=str, indent=1).encode(),
    )


async def reset_environment(
    db: AsyncSession, org_id: str, env_id: str,
    actor_id: str, ip: str | None = None,
) -> DecoyEnvironment:
    env = await get_environment(db, org_id, env_id)
    profile = await get_profile(db, org_id, env.profile_id)
    await _close(db, env)
    await _preserve(db, env, actor_id, "reset")

    # Clear the template point (evidence points are never deleted here).
    # The route handler is responsible for re-capturing the new template point
    # after the machine has been reset and the service is running again.
    if settings.PHANTOM_DECOY_FORK and _fork_enabled(profile):
        await _cleanup_template_point(db, env)
    env.template_point_id = None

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
            env.provider_metadata = {**(env.provider_metadata or {}), "error": result.error}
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
    await _preserve(db, env, actor_id, reason)

    if settings.PHANTOM_DECOY_FORK:
        await _cleanup_template_point(db, env)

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
        DecoySession.updated_at >= utcnow() - _session_idle(),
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
    refill_pool: bool = True,
) -> DecoySession:
    """The address's running session in this decoy, or a new one.

    When PHANTOM_DECOY_FORK is on and the environment type is eligible, a fork
    is claimed from the pool for new sessions.  If the pool is empty the session
    still opens but uses the shared environment (graceful degradation).

    refill_pool=False must be set when called from /check (nginx 2 s timeout).
    Pool refill calls fork_machine on the provider which takes seconds on Virtax.
    """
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

    # Fork claim — only for HTTP sessions on eligible types when flag is on.
    if (settings.PHANTOM_DECOY_FORK and protocol == "http"):
        try:
            profile = await db.get(DecoyProfile, env.profile_id)
            if profile and _fork_enabled(profile):
                fork = await claim_fork(db, env, session)
                # Only refill the pool when the caller permits it (not from /check).
                if fork is not None and refill_pool:
                    try:
                        await fill_fork_pool(db, env, profile)
                    except Exception as refill_exc:
                        logger.warning("Pool refill failed for env %s: %s", env.id, refill_exc)
        except Exception as exc:
            logger.warning("Fork claim failed for session %s, falling back: %s", session.id, exc)

    from app.core.events import publish
    await publish(env.organisation_id, "decoy.session_started", {
        "session_id": session.id, "environment_id": env.id, "source_ip": source_ip,
        "protocol": protocol, "has_fork": bool(session.extra_metadata.get("fork_id")),
    })
    return session


async def record_activity(
    db: AsyncSession, session: DecoySession, activity_type: str, details: dict[str, Any],
    timestamp: datetime | None = None,
) -> None:
    """Counts every action, keeping the first DECOY_MAX_ACTIVITY so a flood does not fill the disk."""
    count = (await db.execute(
        update(DecoySession).where(DecoySession.id == session.id)
        .values(activity_count=DecoySession.activity_count + 1, updated_at=utcnow())
        .returning(DecoySession.activity_count)
        .execution_options(synchronize_session=False)
    )).scalar_one()
    if count <= settings.DECOY_MAX_ACTIVITY:
        db.add(SessionActivity(
            session_id=session.id, organisation_id=session.organisation_id,
            activity_type=activity_type,
            details={key: _text(value) for key, value in details.items() if value is not None},
            timestamp=timestamp or utcnow(),
        ))
    await db.flush()
    from app.core.events import publish
    await publish(session.organisation_id, "decoy.activity", {"session_id": session.id, "activity_type": activity_type})


async def _clear_divert_key(session: DecoySession) -> None:
    """Remove the Redis divert key for a session that has just ended.

    This lets a re-diverted address be re-evaluated normally after its idle
    timeout, rather than being held in the decoy indefinitely by a stale key.
    Best-effort — never raises.
    """
    try:
        from app.core.redis import get_redis
        from app.core.config import settings
        app_id = session.extra_metadata.get("application_id", "")
        key = f"divert:{session.organisation_id}:{app_id}:{session.source_ip}"
        await get_redis().delete(key)
    except Exception:
        pass


async def end_sessions(db: AsyncSession, env_id: str | None = None) -> int:
    """Ends every session in a decoy, capturing and terminating their forks first.

    When called with env_id: ends all active sessions in that environment.
    Without env_id: ends sessions that have been idle longer than DECOY_SESSION_IDLE_MINUTES.
    """
    q = select(DecoySession).where(DecoySession.status == "active")
    q = q.where(DecoySession.environment_id == env_id) if env_id else \
        q.where(DecoySession.updated_at < utcnow() - _session_idle())
    sessions = (await db.execute(q.execution_options(populate_existing=True))).scalars().all()

    # Capture and terminate forks of idle sessions before closing them.
    if settings.PHANTOM_DECOY_FORK and sessions:
        # Collect the unique environment ids we need.
        env_ids = {s.environment_id for s in sessions}
        envs = {
            e.id: e
            for e in (await db.execute(
                select(DecoyEnvironment).where(DecoyEnvironment.id.in_(env_ids))
            )).scalars().all()
        }
        for session in sessions:
            env = envs.get(session.environment_id)
            if env:
                try:
                    await _close_session_fork(db, session, env)
                except Exception as exc:
                    logger.exception("Error closing fork for idle session %s: %s", session.id, exc)

    for session in sessions:
        session.status, session.ended_at = "ended", session.updated_at
        session.duration_seconds = int((session.updated_at - session.created_at).total_seconds())
        # Clear the Redis divert key so the address can be re-evaluated
        # once the idle window expires rather than staying diverted indefinitely.
        await _clear_divert_key(session)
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
    """Takes over what an SSH decoy logged since the last time."""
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
    return any(p.get("protocol") == "ssh" for p in env.exposed_ports or []) \
           and "since" in (env.provider_metadata or {})


def http_port(env: DecoyEnvironment) -> int | None:
    return next(
        (p["port"] for p in env.exposed_ports or []
         if p.get("protocol") == "http" and "port" in p),
        None,
    )


def fork_machine_id(session: DecoySession) -> str | None:
    """The provider machine id of this session's private fork, or None."""
    return session.extra_metadata.get("fork_machine_id")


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
        return False
