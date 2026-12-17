"""Integrations and adapter coverage endpoints."""

from __future__ import annotations

from app.db import Agent, AgentIntegration, get_db
from app.dependencies import CurrentUser, get_current_user, require_roles, verify_agent_in_org
from app.services.onboarding_service import verify_agent_integration
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from trace_adapters import list_adapter_coverages
from trace_mcp.security import MCPCoverageReport
from trace_sdk import TraceClient, TraceConfig

router = APIRouter(prefix="/integrations", tags=["integrations"])


class IntegrationCreateRequest(BaseModel):
    agent_id: str
    framework: str
    integration_method: str
    config: dict = {}


@router.get("/coverages")
async def get_adapter_coverages() -> dict:
    dummy_client = TraceClient(TraceConfig(agent_id="coverage-probe", mode="embedded"))
    adapters = [c.model_dump(mode="json") for c in list_adapter_coverages(dummy_client)]
    mcp_cov = MCPCoverageReport().model_dump(mode="json")
    return {"adapters": adapters, "mcp_proxy": mcp_cov}


@router.get("")
async def list_integrations(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            select(AgentIntegration, Agent)
            .join(Agent, Agent.id == AgentIntegration.agent_id)
            .where(AgentIntegration.organization_id == current_user.organization_id)
        )
    ).all()
    return {
        "items": [
            {
                "id": integ.id,
                "agent_id": integ.agent_id,
                "agent_name": ag.name,
                "framework": integ.framework,
                "integration_method": integ.integration_method,
                "status": integ.status,
                "last_verified_at": integ.last_verified_at.isoformat() if integ.last_verified_at else None,
                "verification_report": integ.verification_report,
            }
            for integ, ag in rows
        ]
    }


@router.post("", status_code=201)
async def create_integration(
    payload: IntegrationCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, payload.agent_id, current_user.organization_id)
    integ = AgentIntegration(
        organization_id=current_user.organization_id,
        agent_id=agent.id,
        framework=payload.framework,
        integration_method=payload.integration_method,
        config=payload.config,
        status="pending_verification",
    )
    db.add(integ)
    await db.commit()
    await db.refresh(integ)
    return {"id": integ.id, "agent_id": agent.id, "status": integ.status}


@router.post("/{integration_id}/test")
async def test_integration(
    integration_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    integ = (
        await db.execute(
            select(AgentIntegration).where(
                AgentIntegration.id == integration_id,
                AgentIntegration.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if integ is None:
        raise HTTPException(status_code=404, detail="Integration not found.")
    agent = await verify_agent_in_org(db, integ.agent_id, current_user.organization_id)
    return await verify_agent_integration(db, agent)
