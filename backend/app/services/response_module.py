"""RESPONSE service: recommendations, approval workflow, execution tracking."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.exceptions import NotFoundError, ValidationError
from app.models.response import (
    ApprovalRecord, ResponseAction, ResponseRecommendation,
)
from app.schemas.response_module import ActionCreate, ApprovalRequest


# ── Recommendations ────────────────────────────────────────────────────────────

async def list_recommendations(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
) -> tuple[list[ResponseRecommendation], int]:
    q = select(ResponseRecommendation).where(ResponseRecommendation.organisation_id == org_id)
    q = q.order_by(ResponseRecommendation.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def create_recommendation_from_report(
    db: AsyncSession, org_id: str, report_id: str,
) -> list[ResponseRecommendation]:
    """Create RESPONSE recommendations from an AI report's recommended actions."""
    from app.models.intelligence import AIReport
    result = await db.execute(
        select(AIReport).where(
            AIReport.id == report_id, AIReport.organisation_id == org_id
        )
    )
    report = result.scalar_one_or_none()
    if not report:
        raise NotFoundError("AI report not found.")

    recommendations = []
    for action in report.recommended_actions or []:
        rec = ResponseRecommendation(
            organisation_id=org_id,
            investigation_id=report.investigation_id,
            incident_id=report.incident_id,
            source="rule_based" if report.is_rule_based else "ai_generated",
            title=action.get("title", "Recommended action"),
            description=(
                f"Derived from {report.report_type} report {report.id}. "
                "Evidence-grounded recommendation."
            ),
            action_type=action.get("action", "custom"),
            risk_classification=action.get("risk", "low"),
            is_production_impacting=action.get("action") in ("block_ip", "isolate_session"),
            requires_approval=True,
            confidence=report.confidence,
            evidence_references=report.evidence_references or [],
            action_parameters=action.get("parameters", {}),
        )
        db.add(rec)
        await db.flush()
        recommendations.append(rec)
    return recommendations


# ── Actions ────────────────────────────────────────────────────────────────────

async def create_action(
    db: AsyncSession, org_id: str, data: ActionCreate,
    actor_id: str, actor_type: str, ip: str | None = None,
) -> ResponseAction:
    action = ResponseAction(
        organisation_id=org_id,
        recommendation_id=data.recommendation_id,
        investigation_id=data.investigation_id,
        action_type=data.action_type,
        title=data.title,
        description=data.description,
        risk_classification=data.risk_classification,
        is_production_impacting=data.is_production_impacting,
        action_parameters=data.action_parameters,
        rollback_plan=data.rollback_plan,
        initiated_by=actor_id,
    )
    db.add(action)
    await db.flush()

    await audit(db, "response.action_created", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="response_action", target_id=action.id,
                context={"action_type": data.action_type}, ip_address=ip)
    return action


async def create_action_from_recommendation(
    db: AsyncSession, org_id: str, rec_id: str,
    actor_id: str, actor_type: str, ip: str | None = None,
) -> ResponseAction:
    result = await db.execute(
        select(ResponseRecommendation).where(
            ResponseRecommendation.id == rec_id,
            ResponseRecommendation.organisation_id == org_id,
        )
    )
    rec = result.scalar_one_or_none()
    if not rec:
        raise NotFoundError("Recommendation not found.")

    action = ResponseAction(
        organisation_id=org_id,
        recommendation_id=rec.id,
        investigation_id=rec.investigation_id,
        action_type=rec.action_type,
        title=rec.title,
        description=rec.description,
        risk_classification=rec.risk_classification,
        is_production_impacting=rec.is_production_impacting,
        action_parameters=rec.action_parameters,
        rollback_plan="Revert applied configuration change and restore previous state.",
        initiated_by=actor_id,
    )
    db.add(action)
    rec.action_id = action.id
    rec.status = "approved" if not rec.requires_approval else "pending"
    db.add(action)
    await db.flush()

    await audit(db, "response.action_created", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="response_action", target_id=action.id,
                context={"from_recommendation": rec.id}, ip_address=ip)
    return action


async def list_actions(
    db: AsyncSession, org_id: str, offset: int = 0, limit: int = 20,
    status: str | None = None,
) -> tuple[list[ResponseAction], int]:
    q = select(ResponseAction).where(ResponseAction.organisation_id == org_id)
    if status:
        q = q.where(ResponseAction.status == status)
    q = q.order_by(ResponseAction.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    result = await db.execute(q.offset(offset).limit(limit))
    return list(result.scalars().all()), total


async def get_action(db: AsyncSession, org_id: str, action_id: str) -> ResponseAction:
    result = await db.execute(
        select(ResponseAction).where(
            ResponseAction.id == action_id, ResponseAction.organisation_id == org_id
        )
    )
    a = result.scalar_one_or_none()
    if not a:
        raise NotFoundError("Action not found.")
    return a


# ── Approvals ──────────────────────────────────────────────────────────────────

async def decide_approval(
    db: AsyncSession, org_id: str, action_id: str, data: ApprovalRequest,
    actor_id: str, actor_type: str, ip: str | None = None,
) -> tuple[ResponseAction, ApprovalRecord]:
    action = await get_action(db, org_id, action_id)

    if action.status != "pending_approval":
        raise ValidationError(
            f"Action is in status '{action.status}', not 'pending_approval'."
        )

    record = ApprovalRecord(
        organisation_id=org_id,
        action_id=action_id,
        actor_id=actor_id,
        actor_type=actor_type,
        decision=data.decision,
        reason=data.reason,
    )
    db.add(record)

    if data.decision == "approved":
        action.status = "approved"
        action.approved_by = actor_id
    else:
        action.status = "rejected"

    await db.flush()

    if action.recommendation_id:
        result = await db.execute(
            select(ResponseRecommendation).where(
                ResponseRecommendation.id == action.recommendation_id
            )
        )
        rec = result.scalar_one_or_none()
        if rec:
            rec.status = "approved" if data.decision == "approved" else "rejected"

    await audit(db, f"response.action_{data.decision}", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="response_action", target_id=action_id,
                context={"reason": data.reason}, ip_address=ip)

    return action, record


async def execute_action(
    db: AsyncSession, org_id: str, action_id: str,
    actor_id: str, actor_type: str, ip: str | None = None,
) -> ResponseAction:
    action = await get_action(db, org_id, action_id)

    if action.status != "approved":
        raise ValidationError(
            f"Action must be approved before execution. Current status: '{action.status}'."
        )

    action.status = "executing"
    action.executed_at = datetime.now(timezone.utc)
    await db.flush()

    # Execution is deliberately constrained: no arbitrary command execution.
    result: dict[str, Any] = {"executed": False}
    try:
        if action.action_type == "block_ip":
            ips = (action.action_parameters or {}).get("ips", [])
            # Record intended blocks as audit-visible outcomes; actual edge enforcement
            # is performed by the customer's own gateway integration.
            result = {
                "executed": True,
                "mechanism": "recommendation_record",
                "ips": ips,
                "note": "IP block recorded for gateway integration; no direct network device control.",
            }
        elif action.action_type == "rate_limit":
            result = {
                "executed": True,
                "mechanism": "recommendation_record",
                "note": "Rate limit recommendation recorded for application integration.",
            }
        elif action.action_type == "monitor":
            result = {"executed": True, "mechanism": "internal_watch", "note": "Monitoring continued."}
        elif action.action_type == "notify":
            result = {"executed": True, "mechanism": "audit_notification",
                      "note": "Notification recorded in audit trail."}
        else:
            result = {
                "executed": True,
                "mechanism": "record_only",
                "note": f"No automated executor for action type '{action.action_type}'. Recorded.",
            }
    except Exception as exc:
        action.status = "failed"
        action.error_message = str(exc)
        await db.flush()
        raise

    action.execution_result = result
    action.status = "completed"
    action.completed_at = datetime.now(timezone.utc)
    await db.flush()

    if action.recommendation_id:
        result_q = await db.execute(
            select(ResponseRecommendation).where(
                ResponseRecommendation.id == action.recommendation_id
            )
        )
        rec = result_q.scalar_one_or_none()
        if rec:
            rec.status = "completed"

    await audit(db, "response.action_executed", actor_type=actor_type, actor_id=actor_id,
                organisation_id=org_id, target_type="response_action", target_id=action_id,
                context=result, ip_address=ip)

    from app.core.events import publish
    await publish(org_id, "response.action_updated", {
        "action_id": action.id,
        "status": action.status,
        "action_type": action.action_type,
    })
    return action
