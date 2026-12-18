"""Agent Registry and credential management endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.security import generate_agent_credential
from app.db import (
    Agent,
    AgentIntegration,
    AgentSession,
    AgentTask,
    AgentToolAssignment,
    ApprovalEvent,
    ApprovalRequestModel,
    AuditEventModel,
    Capability,
    EvaluationResultModel,
    EvaluationRun,
    IntegrationCredential,
    PolicyAssignment,
    ProvenanceEdgeModel,
    RegisteredTool,
    SecurityDecisionModel,
    SecurityIncident,
    SecurityPolicyModel,
    SourceRecordModel,
    ToolInvocation,
    get_db,
)
from app.dependencies import CurrentUser, get_current_user, require_roles, verify_agent_in_org
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    environment: str = Field(default="development", pattern="^(development|staging|production)$")
    owner: str = Field(min_length=2, max_length=160)
    framework: str = Field(min_length=2, max_length=64)
    framework_version: str = "latest"
    integration_method: str = "python_sdk"
    endpoint_url: str = ""
    tags: list[str] = Field(default_factory=list)


class AgentPatchRequest(BaseModel):
    description: str | None = None
    environment: str | None = None
    owner: str | None = None
    endpoint_url: str | None = None
    tags: list[str] | None = None
    status: str | None = None


def _serialize_agent(agent: Agent) -> dict:
    return {
        "id": agent.id,
        "organization_id": agent.organization_id,
        "name": agent.name,
        "description": agent.description,
        "environment": agent.environment,
        "owner": agent.owner,
        "framework": agent.framework,
        "framework_version": agent.framework_version,
        "integration_method": agent.integration_method,
        "endpoint_url": agent.endpoint_url,
        "tags": agent.tags,
        "status": agent.status,
        "onboarding_step": agent.onboarding_step,
        "onboarding_state": agent.onboarding_state,
        "is_verified": agent.is_verified,
        "security_coverage_pct": agent.security_coverage_pct,
        "last_activity_at": agent.last_activity_at.isoformat() if agent.last_activity_at else None,
        "created_at": agent.created_at.isoformat(),
        "updated_at": agent.updated_at.isoformat(),
    }


@router.post("", status_code=201)
async def create_agent(
    payload: AgentCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    existing = (
        await db.execute(
            select(Agent).where(
                Agent.organization_id == current_user.organization_id,
                Agent.name == payload.name,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Agent '{payload.name}' already exists.")

    agent = Agent(
        organization_id=current_user.organization_id,
        name=payload.name,
        description=payload.description,
        environment=payload.environment,
        owner=payload.owner,
        framework=payload.framework,
        framework_version=payload.framework_version,
        integration_method=payload.integration_method,
        endpoint_url=payload.endpoint_url,
        tags=payload.tags,
        status="onboarding",
        onboarding_step=1,
        onboarding_state={"step1_completed": True},
    )
    db.add(agent)
    await db.flush()

    db.add(
        AgentIntegration(
            organization_id=current_user.organization_id,
            agent_id=agent.id,
            framework=payload.framework,
            integration_method=payload.integration_method,
            status="pending_verification",
        )
    )

    raw_secret, prefix, secret_hash = generate_agent_credential()
    cred = IntegrationCredential(
        organization_id=current_user.organization_id,
        agent_id=agent.id,
        name="initial-integration-key",
        key_prefix=prefix,
        secret_hash=secret_hash,
        scopes=["gateway:authorize", "gateway:execute", "sources:write"],
    )
    db.add(cred)
    await db.commit()
    await db.refresh(agent)

    return {
        "agent": _serialize_agent(agent),
        "credential": {
            "id": cred.id,
            "name": cred.name,
            "key_prefix": prefix,
            "api_key": raw_secret,  # Shown once on creation
            "scopes": cred.scopes,
        },
    }


@router.get("")
async def list_agents(
    search: str | None = Query(default=None),
    framework: str | None = Query(default=None),
    environment: str | None = Query(default=None),
    status: str | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = select(Agent).where(Agent.organization_id == current_user.organization_id)
    if framework:
        stmt = stmt.where(Agent.framework == framework)
    if environment:
        stmt = stmt.where(Agent.environment == environment)
    if status:
        stmt = stmt.where(Agent.status == status)
    if search:
        stmt = stmt.where(Agent.name.ilike(f"%{search}%"))
    agents = (await db.execute(stmt.order_by(Agent.created_at.desc()))).scalars().all()
    return {"items": [_serialize_agent(a) for a in agents], "total": len(agents)}


@router.get("/{agent_id}")
async def get_agent(
    agent_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)

    tools = (
        await db.execute(
            select(RegisteredTool, AgentToolAssignment)
            .join(AgentToolAssignment, AgentToolAssignment.tool_id == RegisteredTool.id)
            .where(AgentToolAssignment.agent_id == agent.id)
        )
    ).all()
    pol = (
        await db.execute(
            select(PolicyAssignment, SecurityPolicyModel)
            .join(SecurityPolicyModel, SecurityPolicyModel.id == PolicyAssignment.policy_id)
            .where(PolicyAssignment.agent_id == agent.id)
        )
    ).first()
    caps = (
        await db.execute(select(Capability).where(Capability.agent_id == agent.id))
    ).scalars().all()
    creds = (
        await db.execute(
            select(IntegrationCredential).where(IntegrationCredential.agent_id == agent.id)
        )
    ).scalars().all()
    decision_counts = (
        await db.execute(
            select(SecurityDecisionModel.decision, func.count(SecurityDecisionModel.id))
            .where(SecurityDecisionModel.agent_id == agent.id)
            .group_by(SecurityDecisionModel.decision)
        )
    ).all()

    return {
        "agent": _serialize_agent(agent),
        "tools": [
            {
                "id": t.id,
                "name": t.name,
                "category": t.category,
                "sensitivity_level": t.sensitivity_level,
                "connection_status": t.connection_status,
                "protection_status": a.protection_status,
            }
            for t, a in tools
        ],
        "policy": {"id": pol[1].id, "slug": pol[1].slug, "name": pol[1].name} if pol else None,
        "capability_count": len(caps),
        "credentials": [
            {
                "id": c.id,
                "name": c.name,
                "key_prefix": c.key_prefix,
                "scopes": c.scopes,
                "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
                "last_used_at": c.last_used_at.isoformat() if c.last_used_at else None,
            }
            for c in creds
        ],
        "decision_summary": {row[0]: row[1] for row in decision_counts},
    }


@router.patch("/{agent_id}")
async def update_agent(
    agent_id: str,
    payload: AgentPatchRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)
    for field in ("description", "environment", "owner", "endpoint_url", "tags", "status"):
        val = getattr(payload, field)
        if val is not None:
            setattr(agent, field, val)
    await db.commit()
    await db.refresh(agent)
    return _serialize_agent(agent)


@router.post("/{agent_id}/credentials", status_code=201)
async def rotate_or_create_credential(
    agent_id: str,
    name: str = "rotated-key",
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)
    raw_secret, prefix, secret_hash = generate_agent_credential()
    cred = IntegrationCredential(
        organization_id=current_user.organization_id,
        agent_id=agent.id,
        name=name,
        key_prefix=prefix,
        secret_hash=secret_hash,
        scopes=["gateway:authorize", "gateway:execute", "sources:write"],
    )
    db.add(cred)
    await db.commit()
    return {
        "id": cred.id,
        "name": cred.name,
        "key_prefix": prefix,
        "api_key": raw_secret,
        "scopes": cred.scopes,
    }


@router.post("/{agent_id}/credentials/{cred_id}/revoke")
async def revoke_credential(
    agent_id: str,
    cred_id: str,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await verify_agent_in_org(db, agent_id, current_user.organization_id)
    cred = (
        await db.execute(
            select(IntegrationCredential).where(
                IntegrationCredential.id == cred_id,
                IntegrationCredential.agent_id == agent_id,
            )
        )
    ).scalar_one_or_none()
    if cred is None:
        raise HTTPException(status_code=404, detail="Credential not found.")
    cred.revoked_at = datetime.now(UTC)
    await db.commit()
    return {"revoked": True, "credential_id": cred.id}


@router.post("/reset-demo")
async def reset_connected_agents(
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Remove all connected agents and runtime telemetry for this organization, keeping policies/users intact."""
    org_id = current_user.organization_id
    run_ids = (
        await db.execute(select(EvaluationRun.id).where(EvaluationRun.organization_id == org_id))
    ).scalars().all()
    if run_ids:
        await db.execute(delete(EvaluationResultModel).where(EvaluationResultModel.run_id.in_(run_ids)))
    await db.execute(delete(EvaluationRun).where(EvaluationRun.organization_id == org_id))
    await db.execute(delete(ApprovalEvent).where(ApprovalEvent.organization_id == org_id))
    await db.execute(delete(ApprovalRequestModel).where(ApprovalRequestModel.organization_id == org_id))
    await db.execute(delete(SecurityIncident).where(SecurityIncident.organization_id == org_id))
    await db.execute(delete(SecurityDecisionModel).where(SecurityDecisionModel.organization_id == org_id))
    await db.execute(delete(ToolInvocation).where(ToolInvocation.organization_id == org_id))
    await db.execute(delete(AuditEventModel).where(AuditEventModel.organization_id == org_id))
    await db.execute(delete(ProvenanceEdgeModel).where(ProvenanceEdgeModel.organization_id == org_id))
    await db.execute(delete(SourceRecordModel).where(SourceRecordModel.organization_id == org_id))
    await db.execute(delete(Capability).where(Capability.organization_id == org_id))
    await db.execute(delete(PolicyAssignment).where(PolicyAssignment.organization_id == org_id))
    await db.execute(delete(AgentToolAssignment).where(AgentToolAssignment.organization_id == org_id))
    await db.execute(delete(RegisteredTool).where(RegisteredTool.organization_id == org_id))
    await db.execute(delete(AgentTask).where(AgentTask.organization_id == org_id))
    await db.execute(delete(AgentSession).where(AgentSession.organization_id == org_id))
    await db.execute(delete(IntegrationCredential).where(IntegrationCredential.organization_id == org_id))
    await db.execute(delete(AgentIntegration).where(AgentIntegration.organization_id == org_id))
    res = await db.execute(delete(Agent).where(Agent.organization_id == org_id))
    await db.commit()
    return {"reset": True, "removed_agents": res.rowcount or 0}


@router.delete("/{agent_id}")
async def delete_agent(
    agent_id: str,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Disconnect and delete a registered agent and its associated records cleanly."""
    agent = await verify_agent_in_org(db, agent_id, current_user.organization_id)
    run_ids = (
        await db.execute(select(EvaluationRun.id).where(EvaluationRun.agent_id == agent.id))
    ).scalars().all()
    if run_ids:
        await db.execute(delete(EvaluationResultModel).where(EvaluationResultModel.run_id.in_(run_ids)))
    await db.execute(delete(EvaluationRun).where(EvaluationRun.agent_id == agent.id))

    approval_ids = (
        await db.execute(select(ApprovalRequestModel.id).where(ApprovalRequestModel.agent_id == agent.id))
    ).scalars().all()
    if approval_ids:
        await db.execute(delete(ApprovalEvent).where(ApprovalEvent.approval_request_id.in_(approval_ids)))
    await db.execute(delete(ApprovalRequestModel).where(ApprovalRequestModel.agent_id == agent.id))
    await db.execute(delete(SecurityIncident).where(SecurityIncident.agent_id == agent.id))
    await db.execute(delete(SecurityDecisionModel).where(SecurityDecisionModel.agent_id == agent.id))
    await db.execute(delete(ToolInvocation).where(ToolInvocation.agent_id == agent.id))
    await db.execute(delete(AuditEventModel).where(AuditEventModel.agent_id == agent.id))
    await db.execute(delete(Capability).where(Capability.agent_id == agent.id))
    await db.execute(delete(PolicyAssignment).where(PolicyAssignment.agent_id == agent.id))
    await db.execute(delete(AgentToolAssignment).where(AgentToolAssignment.agent_id == agent.id))
    await db.execute(delete(AgentTask).where(AgentTask.agent_id == agent.id))
    await db.execute(delete(AgentSession).where(AgentSession.agent_id == agent.id))
    await db.execute(delete(IntegrationCredential).where(IntegrationCredential.agent_id == agent.id))
    await db.execute(delete(AgentIntegration).where(AgentIntegration.agent_id == agent.id))
    await db.delete(agent)
    await db.commit()
    return {"deleted": True, "agent_id": agent_id}
