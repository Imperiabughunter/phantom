"""Local test gateway for demonstrating traffic routing decisions.

IMPORTANT: This is a LOCAL GATEWAY IMPLEMENTATION for development and testing.
It is not a deployment to an external production ingress. It demonstrates the
routing decision point: suspicious sessions are diverted to a decoy BEFORE
reaching the protected production service.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, get_auth_context
from app.database.base import get_db
from app.models.ghost import DecoyEnvironment

router = APIRouter(prefix="/api/v1/gateway", tags=["gateway"])


class GatewayProbeRequest(BaseModel):
    application_id: str
    source_ip: str | None = None
    risk_score: float = Field(default=0.0, ge=0.0, le=1.0)
    path: str = "/"
    user_agent: str | None = None


class GatewayProbeResponse(BaseModel):
    decision: str  # routed_to_production | routed_to_decoy
    decoy_environment_id: str | None = None
    reason: str
    local_gateway: bool = True  # This endpoint is a local test gateway, not a live production ingress


@router.post("/probe", response_model=GatewayProbeResponse)
async def probe_routing(
    data: GatewayProbeRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Evaluate the routing decision for a request using real HTTP request data.

    This local gateway consults routing policies and active decoy environments.
    """
    from sqlalchemy import select
    from app.models.ghost import RoutingPolicy

    # Find highest priority active policy for this application
    result = await db.execute(
        select(RoutingPolicy).where(
            RoutingPolicy.organisation_id == ctx.organisation.id,
            RoutingPolicy.application_id == data.application_id,
            RoutingPolicy.is_active == True,
        ).order_by(RoutingPolicy.priority.asc())
    )
    policy = None
    for candidate in result.scalars().all():
        conditions = candidate.conditions or {}
        threshold = conditions.get("risk_score_threshold", 0.6)
        if data.risk_score >= threshold:
            policy = candidate
            break

    if not policy:
        return GatewayProbeResponse(
            decision="routed_to_production",
            reason="No routing policy matched; request would proceed to production.",
        )

    # Find a running decoy environment for this profile
    result = await db.execute(
        select(DecoyEnvironment).where(
            DecoyEnvironment.organisation_id == ctx.organisation.id,
            DecoyEnvironment.profile_id == policy.decoy_profile_id,
            DecoyEnvironment.status == "running",
        ).order_by(DecoyEnvironment.created_at.desc()).limit(1)
    )
    env = result.scalars().first()

    if not env:
        return GatewayProbeResponse(
            decision="routed_to_production",
            reason="Routing policy matched but no running decoy environment is "
                   "available for the configured profile. Request proceeds to "
                   "production rather than being dropped.",
        )

    # Record a decoy session for this routed request
    from app.services.ghost import record_session
    session = await record_session(
        db, ctx.organisation.id, env.id,
        source_ip=data.source_ip or (request.client.host if request.client else "unknown"),
        protocol="http",
        user_agent=data.user_agent,
    )

    # Record session activity
    from app.models.ghost import SessionActivity
    db.add(SessionActivity(
        session_id=session.id,
        organisation_id=ctx.organisation.id,
        activity_type="http_request",
        details={"path": data.path, "routed_by_policy": policy.id},
    ))
    await db.flush()

    return GatewayProbeResponse(
        decision="routed_to_decoy",
        decoy_environment_id=env.id,
        reason=(
            "[LOCAL GATEWAY] Routing policy matched; request is diverted to decoy "
            f"environment {env.id} before reaching production. Session {session.id} recorded."
        ),
    )
