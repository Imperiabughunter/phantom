"""Background workers for GHOST provisioning and cleanup."""
from __future__ import annotations

from datetime import datetime, timezone


async def provision_environment_job(ctx, org_id: str, env_id: str, profile_id: str) -> dict:
    """Provision a decoy environment through NERVE. Runs in the ARQ worker."""
    from app.database import AsyncSessionLocal
    from app.models.ghost import DecoyEnvironment, DecoyProfile
    from app.models.nerve import InfrastructureOperation, InfrastructureResource
    from app.modules.nerve.provider import get_provider
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(DecoyEnvironment).where(DecoyEnvironment.id == env_id)
        )
        env = result.scalar_one_or_none()
        if not env:
            return {"status": "failed", "error": "environment_not_found"}

        result = await db.execute(
            select(DecoyProfile).where(DecoyProfile.id == profile_id)
        )
        profile = result.scalar_one_or_none()

        provider = get_provider()
        machine_result = await provider.create_machine(
            name=f"decoy-{env_id[:8]}",
            image=profile.os_image if profile else "ubuntu-24.04",
            resources=profile.resource_limits if profile else {},
            purpose="decoy",
        )

        if machine_result.status == "completed":
            env.provider_resource_id = machine_result.resource_id
            machine = await provider.get_machine(machine_result.resource_id)
            env.ip_address = machine.get("ip")
            env.status = "running"
            env.exposed_ports = profile.exposed_services if profile else []
        else:
            env.status = "failed"
            env.provider_metadata = {"error": machine_result.error}

        op = InfrastructureOperation(
            organisation_id=org_id,
            resource_id=env.provider_resource_id,
            provider=provider.name,
            is_simulated=provider.is_simulated,
            operation="create_machine",
            status="completed" if machine_result.status == "completed" else "failed",
            response_payload=machine_result.to_dict(),
            error_message=machine_result.error,
            completed_at=datetime.now(timezone.utc),
        )
        db.add(op)
        await db.commit()

        # Inline fallback provisioning for dev mode without worker: the environment
        # status above already reflects the provider result.

    return {"status": env.status, "environment_id": env_id}


async def cleanup_expired_environments_job(ctx) -> dict:
    """Terminate environments whose lifetime has elapsed."""
    from app.database import AsyncSessionLocal
    from app.models.ghost import DecoyEnvironment, DecoyProfile
    from app.modules.nerve.provider import get_provider
    from sqlalchemy import select

    terminated = []
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(DecoyEnvironment).where(
                DecoyEnvironment.status.in_(["running", "provisioning"])
            )
        )
        provider = get_provider()
        for env in result.scalars().all():
            prof_result = await db.execute(
                select(DecoyProfile).where(DecoyProfile.id == env.profile_id)
            )
            profile = prof_result.scalar_one_or_none()
            lifetime = profile.lifetime_minutes if profile else 120
            created = env.created_at.replace(tzinfo=timezone.utc) if env.created_at.tzinfo is None else env.created_at
            age_minutes = (datetime.now(timezone.utc) - created).total_seconds() / 60
            if age_minutes > lifetime:
                if env.provider_resource_id:
                    await provider.terminate_machine(env.provider_resource_id)
                env.status = "terminated"
                env.terminated_at = datetime.now(timezone.utc)
                env.termination_reason = "lifetime_expired"
                terminated.append(env.id)
        await db.commit()
    return {"terminated": terminated}
