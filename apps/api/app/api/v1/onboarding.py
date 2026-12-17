"""8-step Agent Onboarding workflow API endpoints."""

from __future__ import annotations

from typing import Any

from app.api.v1.agents import AgentCreateRequest, _serialize_agent, create_agent
from app.db import (
    AgentIntegration,
    AgentToolAssignment,
    ApprovalRequestModel,
    Capability,
    PolicyAssignment,
    SecurityDecisionModel,
    SecurityPolicyModel,
    get_db,
)
from app.dependencies import (
    CurrentUser,
    authenticate_agent_or_user,
    get_current_user,
    require_roles,
    verify_agent_in_org,
)
from app.services.onboarding_service import generate_integration_guide, verify_agent_integration
from app.services.playground_service import attach_domain_tool_bundle, list_all_onboarding_bundles
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


class DomainBundleRequest(BaseModel):
    domain: str = Field(
        pattern="^(insurance|finance|inbox|support|hr_recruiting|ecommerce|engineering|cloud_ops)$"
    )


class OnboardingStepUpdate(BaseModel):
    step: int = Field(ge=1, le=8)
    framework: str | None = None
    integration_method: str | None = None
    state_patch: dict[str, Any] = Field(default_factory=dict)


@router.post("/register", status_code=201)
async def onboarding_register(
    payload: AgentCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await create_agent(payload=payload, current_user=current_user, db=db)


@router.patch("/{agent_id}/step")
async def update_onboarding_step(
    agent_id: str,
    payload: OnboardingStepUpdate,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)
    if payload.framework:
        agent.framework = payload.framework
    if payload.integration_method:
        agent.integration_method = payload.integration_method
        integ = (
            await db.execute(select(AgentIntegration).where(AgentIntegration.agent_id == agent.id))
        ).scalar_one_or_none()
        if integ:
            integ.framework = agent.framework
            integ.integration_method = agent.integration_method
    merged_state = dict(agent.onboarding_state or {})
    merged_state.update(payload.state_patch)
    agent.onboarding_state = merged_state
    agent.onboarding_step = max(agent.onboarding_step, payload.step)
    await db.commit()
    await db.refresh(agent)
    return _serialize_agent(agent)


@router.get("/{agent_id}/snippets")
async def get_onboarding_snippets(
    agent_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)
    return generate_integration_guide(
        agent_id=agent.id,
        organization_id=agent.organization_id,
        agent_name=agent.name,
        framework=agent.framework,
        integration_method=agent.integration_method,
    )


@router.post("/{agent_id}/verify")
async def verify_onboarding(
    agent_id: str,
    auth_ctx: tuple[str, str | None] = Depends(authenticate_agent_or_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_id, auth_agent_id = auth_ctx
    if auth_agent_id and auth_agent_id != agent_id:
        raise HTTPException(status_code=403, detail="Credential cannot verify a different agent.")
    agent = await verify_agent_in_org(db, agent_id, org_id)
    return await verify_agent_integration(db, agent)


@router.get("/bundles")
async def get_onboarding_bundles(
    current_user: CurrentUser = Depends(get_current_user),
) -> dict:
    """List all 8 realistic industry tool bundles available during agent onboarding."""
    return {"items": list_all_onboarding_bundles()}


@router.post("/{agent_id}/bundle")
async def attach_onboarding_bundle(
    agent_id: str,
    payload: DomainBundleRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Attach a 1-click realistic domain tool bundle and least-privilege capabilities."""
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)
    try:
        tools = await attach_domain_tool_bundle(
            db, agent=agent, domain=payload.domain, user_id=current_user.user_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    agent.onboarding_step = max(agent.onboarding_step, 3)
    await db.commit()
    return {"agent_id": agent.id, "domain": payload.domain, "tools_registered": tools}


@router.post("/{agent_id}/activate")
async def activate_agent(
    agent_id: str,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst", "developer")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)
    report = await verify_agent_integration(db, agent)
    if not report["verified"]:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Agent cannot be activated until all integration verification checks pass.",
                "gaps": report["gaps"],
                "checks": report["checks"],
            },
        )
    agent.status = "active"
    agent.onboarding_step = max(agent.onboarding_step, 7)
    await db.commit()
    await db.refresh(agent)
    return {"activated": True, "agent": _serialize_agent(agent), "verification": report}


@router.get("/{agent_id}/status")
async def onboarding_status(
    agent_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)
    tool_count = (
        await db.execute(
            select(func.count(AgentToolAssignment.id)).where(
                AgentToolAssignment.agent_id == agent.id
            )
        )
    ).scalar_one()
    cap_count = (
        await db.execute(select(func.count(Capability.id)).where(Capability.agent_id == agent.id))
    ).scalar_one()
    pol = (
        await db.execute(
            select(PolicyAssignment, SecurityPolicyModel)
            .join(SecurityPolicyModel, SecurityPolicyModel.id == PolicyAssignment.policy_id)
            .where(PolicyAssignment.agent_id == agent.id)
        )
    ).first()
    total_calls = (
        await db.execute(
            select(func.count(SecurityDecisionModel.id)).where(
                SecurityDecisionModel.agent_id == agent.id
            )
        )
    ).scalar_one()
    blocked_calls = (
        await db.execute(
            select(func.count(SecurityDecisionModel.id)).where(
                SecurityDecisionModel.agent_id == agent.id,
                SecurityDecisionModel.decision == "BLOCK",
            )
        )
    ).scalar_one()
    pending_approvals = (
        await db.execute(
            select(func.count(ApprovalRequestModel.id)).where(
                ApprovalRequestModel.agent_id == agent.id,
                ApprovalRequestModel.status == "PENDING",
            )
        )
    ).scalar_one()

    return {
        "agent": _serialize_agent(agent),
        "connected_tools": tool_count,
        "capability_rules": cap_count,
        "active_policy": {"id": pol[1].id, "slug": pol[1].slug, "name": pol[1].name} if pol else None,
        "metrics": {
            "protected_tool_calls": total_calls,
            "blocked_actions": blocked_calls,
            "pending_approvals": pending_approvals,
        },
    }
