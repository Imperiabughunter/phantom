"""Overview metrics route — all values from real backend data."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, get_auth_context
from app.database.base import get_db
from app.models.core import APIKey, Application, AuditLog
from app.models.detective import Investigation
from app.models.ghost import DecoyEnvironment
from app.models.parallel import AnalysisJob
from app.models.sentinel import Incident, SecurityEvent

router = APIRouter(prefix="/api/v1/overview", tags=["overview"])


@router.get("/metrics")
async def overview_metrics(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    org_id = ctx.organisation.id

    async def count(model, *filters):
        q = select(func.count()).select_from(model).where(model.organisation_id == org_id)
        for f in filters:
            q = q.where(f)
        return (await db.execute(q)).scalar_one()

    total_events = await count(SecurityEvent)
    open_incidents = await count(Incident, Incident.status.in_(["open", "investigating"]))
    active_investigations = await count(
        Investigation, Investigation.status.in_(["open", "active"])
    )
    active_decoys = await count(
        DecoyEnvironment, DecoyEnvironment.status.in_(["running", "provisioning"])
    )
    analysis_jobs = await count(AnalysisJob)
    running_jobs = await count(AnalysisJob, AnalysisJob.status.in_(["running", "pending", "queued"]))
    total_apps = await count(Application)
    total_keys = await count(APIKey)

    # Severity distribution of events
    severity_dist = {}
    result = await db.execute(
        select(SecurityEvent.severity, func.count())
        .where(SecurityEvent.organisation_id == org_id)
        .group_by(SecurityEvent.severity)
    )
    for severity, cnt in result.all():
        severity_dist[severity] = cnt

    # Recent activity from audit log
    recent_activity = []
    result = await db.execute(
        select(AuditLog).where(AuditLog.organisation_id == org_id)
        .order_by(AuditLog.created_at.desc()).limit(15)
    )
    for entry in result.scalars().all():
        recent_activity.append({
            "action": entry.action,
            "actor_type": entry.actor_type,
            "target_type": entry.target_type,
            "timestamp": entry.created_at.isoformat(),
        })

    return {
        "total_events": total_events,
        "open_incidents": open_incidents,
        "active_investigations": active_investigations,
        "active_decoy_environments": active_decoys,
        "analysis_jobs": analysis_jobs,
        "running_analysis_jobs": running_jobs,
        "applications": total_apps,
        "api_keys": total_keys,
        "severity_distribution": severity_dist,
        "recent_activity": recent_activity,
        "organisation": {"id": ctx.organisation.id, "name": ctx.organisation.name},
    }


@router.get("/system-status")
async def system_status(ctx: AuthContext = Depends(get_auth_context)):
    from app.modules.nerve.provider import get_provider
    from app.core.redis import check_redis_health
    from app.services.intelligence import get_ai_provider
    from app.core.config import settings

    provider = get_provider()
    ai_provider = get_ai_provider()

    return {
        "infrastructure": {
            "provider": provider.name,
            "simulated": provider.is_simulated,
            "health": await provider.health_check(),
        },
        "redis": {"available": await check_redis_health()},
        "ai": {
            "provider": ai_provider.name,
            "rule_based": ai_provider.is_rule_based,
        },
        "environment": settings.APP_ENV,
    }
