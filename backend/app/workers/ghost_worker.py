"""Background worker for GHOST: records what happens in SSH decoys, and ends what is over."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

logger = logging.getLogger("phantom.worker")
_recording = asyncio.Lock()


async def cleanup_expired_environments_job(ctx) -> dict:
    """Terminate environments whose lifetime has elapsed."""
    from app.database import AsyncSessionLocal
    from app.models.ghost import DecoyEnvironment, DecoyProfile
    from app.core.exceptions import InfrastructureError
    from app.services.ghost import terminate_environment
    from sqlalchemy import select

    terminated = []
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(DecoyEnvironment).where(
                DecoyEnvironment.status.in_(["running", "provisioning"])
            )
        )
        for env in result.scalars().all():
            profile = await db.get(DecoyProfile, env.profile_id)
            lifetime = profile.lifetime_minutes if profile else 120
            created = env.created_at if env.created_at.tzinfo else env.created_at.replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - created).total_seconds() / 60 <= lifetime:
                continue
            try:
                await terminate_environment(
                    db, env.organisation_id, env.id, actor_id="system", reason="lifetime_expired"
                )
                terminated.append(env.id)
            except InfrastructureError:
                logger.exception("Could not end decoy %s; trying again at the next run", env.id)
        await db.commit()
    return {"terminated": terminated}


async def record_sessions_job(ctx) -> dict:
    """Take over the log of every SSH decoy, and end sessions that went quiet."""
    if _recording.locked():  # a slow run is still busy: reading along would record everything twice
        return {"recorded": 0, "ended": 0}
    async with _recording:
        return await _record_sessions()


async def _record_sessions() -> dict:
    from app.database import AsyncSessionLocal
    from app.models.ghost import DecoyEnvironment
    from app.core.exceptions import InfrastructureError
    from app.services.ghost import collect_ssh, end_sessions, is_ssh
    from sqlalchemy import select

    recorded, local_done = 0, False
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(DecoyEnvironment).where(DecoyEnvironment.status == "running")
            .order_by(DecoyEnvironment.created_at.desc())
        )
        for env in result.scalars().all():
            # All local decoys share one container: its log belongs to the newest.
            if not is_ssh(env) or (env.is_simulated and local_done):
                continue
            local_done = local_done or env.is_simulated
            try:
                recorded += await collect_ssh(db, env)
            except InfrastructureError:
                logger.exception("Could not read the log of decoy %s; trying again at the next run", env.id)
            await db.commit()
        ended = await end_sessions(db)
        await db.commit()
    return {"recorded": recorded, "ended": ended}
