"""Human Approval Center endpoints — approving executes the exact hash-bound action."""

from __future__ import annotations

from datetime import UTC, datetime
from trace import ActionRequest, OperationType
from trace.contracts.actions import compute_action_hash

from app.core.config import get_settings
from app.db import Agent, ApprovalEvent, ApprovalRequestModel, Membership, get_db
from app.dependencies import CurrentUser, get_current_user, require_roles
from app.services.event_bus import event_bus
from app.services.gateway_service import append_db_audit_event, evaluate_and_execute_db
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ApprovalDecisionPayload(BaseModel):
    comment: str = ""


@router.get("")
async def list_approvals(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = (
        select(ApprovalRequestModel, Agent)
        .join(Agent, Agent.id == ApprovalRequestModel.agent_id)
        .where(ApprovalRequestModel.organization_id == current_user.organization_id)
    )
    if status_filter:
        stmt = stmt.where(ApprovalRequestModel.status == status_filter)
    rows = (await db.execute(stmt.order_by(ApprovalRequestModel.created_at.desc()))).all()
    return {
        "items": [
            {
                "id": ar.id,
                "decision_id": ar.decision_id,
                "agent_id": ar.agent_id,
                "agent_name": ag.name,
                "session_id": ar.session_id,
                "task_id": ar.task_id,
                "tool_name": ar.tool_name,
                "requested_operation": ar.requested_operation,
                "target_resource": ar.target_resource,
                "arguments": ar.arguments_json,
                "original_user_task": ar.original_user_task,
                "source_evidence": ar.source_evidence_json,
                "risk_level": ar.risk_level,
                "reason": ar.reason,
                "policy_id": ar.policy_id,
                "policy_version": ar.policy_version,
                "action_hash": ar.action_hash,
                "status": ar.status,
                "reviewer_id": ar.reviewer_id,
                "reviewer_comment": ar.reviewer_comment,
                "created_at": ar.created_at.isoformat(),
                "decided_at": ar.decided_at.isoformat() if ar.decided_at else None,
            }
            for ar, ag in rows
        ]
    }


@router.post("/{approval_id}/approve")
async def approve_request(
    approval_id: str,
    payload: ApprovalDecisionPayload,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst", "approver")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ar = (
        await db.execute(
            select(ApprovalRequestModel).where(
                ApprovalRequestModel.id == approval_id,
                ApprovalRequestModel.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if ar is None:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if ar.status != "PENDING":
        raise HTTPException(
            status_code=409,
            detail=f"Approval request is already '{ar.status}' and cannot be approved again.",
        )

    settings = get_settings()
    source_meta = ar.source_evidence_json or {}
    requested_by = source_meta.get("requested_by_user_id")
    if settings.enforce_two_person_approval and requested_by and requested_by == current_user.user_id:
        reviewer_count = (
            await db.execute(
                select(func.count(Membership.id)).where(
                    Membership.organization_id == current_user.organization_id,
                    Membership.role.in_(("admin", "security_analyst", "approver")),
                )
            )
        ).scalar_one()
        if reviewer_count > 1 or source_meta.get("strict_two_person"):
            raise HTTPException(
                status_code=403,
                detail="Separation of duties violation: another authorized reviewer must approve actions you initiated.",
            )

    # Verify action hash integrity before executing
    recomputed_hash = compute_action_hash(
        agent_id=ar.agent_id,
        task_id=ar.task_id,
        tool_name=ar.tool_name,
        operation=ar.requested_operation,
        target_resource=ar.target_resource,
        arguments=ar.arguments_json,
        policy_version=ar.policy_version,
    )
    if recomputed_hash != ar.action_hash:
        ar.status = "INVALIDATED"
        await db.commit()
        raise HTTPException(
            status_code=409, detail="Action hash mismatch; approval invalidated."
        )

    ar.status = "APPROVED"
    ar.reviewer_id = current_user.user_id
    ar.reviewer_comment = payload.comment
    ar.decided_at = datetime.now(UTC)
    db.add(
        ApprovalEvent(
            approval_request_id=ar.id,
            organization_id=current_user.organization_id,
            actor_user_id=current_user.user_id,
            action="APPROVED",
            comment=payload.comment,
            action_hash=ar.action_hash,
        )
    )
    await db.flush()

    agent = (await db.execute(select(Agent).where(Agent.id == ar.agent_id))).scalar_one()
    replay = ActionRequest(
        organization_id=ar.organization_id,
        agent_id=ar.agent_id,
        session_id=ar.session_id,
        task_id=ar.task_id,
        framework=agent.framework,
        tool_name=ar.tool_name,
        operation=OperationType(ar.requested_operation),
        target_resource=ar.target_resource,
        arguments=ar.arguments_json,
        influencing_source_ids=list(
            (ar.source_evidence_json or {}).get("influencing_source_ids", [])
        ),
        approval_id=ar.id,
        action_rationale=ar.original_user_task,
    )
    exec_result = await evaluate_and_execute_db(db, agent, replay, execute_tool=True)
    if exec_result.executed:
        ar.status = "EXECUTED"
        await db.commit()

    await event_bus.publish(
        current_user.organization_id,
        {
            "event_type": "approval_resolved",
            "approval_id": ar.id,
            "status": ar.status,
            "reviewer_id": current_user.user_id,
            "executed": exec_result.executed,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )
    return {
        "approval_id": ar.id,
        "status": ar.status,
        "executed": exec_result.executed,
        "output": exec_result.output,
    }


@router.post("/{approval_id}/reject")
async def reject_request(
    approval_id: str,
    payload: ApprovalDecisionPayload,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst", "approver")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ar = (
        await db.execute(
            select(ApprovalRequestModel).where(
                ApprovalRequestModel.id == approval_id,
                ApprovalRequestModel.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if ar is None:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if ar.status != "PENDING":
        raise HTTPException(status_code=409, detail=f"Approval request is already '{ar.status}'.")

    ar.status = "REJECTED"
    ar.reviewer_id = current_user.user_id
    ar.reviewer_comment = payload.comment
    ar.decided_at = datetime.now(UTC)
    db.add(
        ApprovalEvent(
            approval_request_id=ar.id,
            organization_id=current_user.organization_id,
            actor_user_id=current_user.user_id,
            action="REJECTED",
            comment=payload.comment,
            action_hash=ar.action_hash,
        )
    )
    await append_db_audit_event(
        db,
        organization_id=current_user.organization_id,
        agent_id=ar.agent_id,
        session_id=ar.session_id,
        task_id=ar.task_id,
        event_type="HUMAN_APPROVAL_REJECTED",
        decision_id=ar.decision_id,
        tool_name=ar.tool_name,
        decision="BLOCK",
        risk_level=ar.risk_level,
        policy_id=ar.policy_id,
        policy_version=ar.policy_version,
        actor_id=current_user.user_id,
        payload={"approval_id": ar.id, "comment": payload.comment},
    )
    await db.commit()
    return {"approval_id": ar.id, "status": ar.status}
