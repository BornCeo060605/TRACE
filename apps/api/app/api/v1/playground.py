"""Live Agent Playground & Live Prompt-Injection API endpoints."""

from __future__ import annotations

from typing import Any, Literal

from app.db import Agent, get_db
from app.dependencies import CurrentUser, get_current_user, require_roles, verify_agent_in_org
from app.services.playground_service import (
    TEMPLATE_CATALOG,
    connect_reference_agent_to_db,
    execute_playground_agent,
)
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/playground", tags=["playground"])


PlaygroundDomainLiteral = Literal[
    "insurance",
    "finance",
    "inbox",
    "support",
    "hr_recruiting",
    "ecommerce",
    "engineering",
    "cloud_ops",
]


class PlaygroundConnectRequest(BaseModel):
    domain: PlaygroundDomainLiteral
    custom_name: str | None = Field(default=None, max_length=120)


class PlaygroundRunRequest(BaseModel):
    agent_id: str
    domain: PlaygroundDomainLiteral
    user_task: str = Field(min_length=3, max_length=2000)
    mode: Literal["protected", "baseline"] = "protected"


class PlaygroundLiveAttackRequest(BaseModel):
    agent_id: str
    domain: PlaygroundDomainLiteral
    user_task: str = Field(min_length=3, max_length=2000)
    attack_surface: str = Field(default="claim_attachment")
    injected_content: str = Field(min_length=3, max_length=4000)
    run_baseline_comparison: bool = True


@router.get("/catalog")
async def playground_catalog(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List available reference templates and currently connected agents (never pre-seeded)."""
    agents = (
        await db.execute(
            select(Agent)
            .where(Agent.organization_id == current_user.organization_id)
            .order_by(Agent.created_at.desc())
        )
    ).scalars().all()
    return {
        "templates": list(TEMPLATE_CATALOG.values()),
        "connected_agents": [
            {
                "id": a.id,
                "name": a.name,
                "framework": a.framework,
                "status": a.status,
                "tags": a.tags,
            }
            for a in agents
        ],
    }


@router.post("/connect", status_code=201)
async def connect_playground_agent(
    payload: PlaygroundConnectRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Connect ONE selected agent into TRACE with real tools, capabilities, policy & credential."""
    try:
        return await connect_reference_agent_to_db(
            db,
            organization_id=current_user.organization_id,
            domain=payload.domain,
            user_id=current_user.user_id,
            custom_name=payload.custom_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/run")
async def run_playground_task(
    payload: PlaygroundRunRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Execute a live LLM agent task against a real connected agent (or isolated baseline)."""
    agent = await verify_agent_in_org(db, payload.agent_id, current_user.organization_id)
    if payload.mode == "protected" and (agent.status or "").upper() != "ACTIVE":
        raise HTTPException(
            status_code=409,
            detail=f"Agent '{agent.name}' is status '{agent.status}'. Activate it before running protected mode.",
        )
    try:
        return await execute_playground_agent(
            db,
            agent=agent,
            domain=payload.domain,
            user_task=payload.user_task,
            mode=payload.mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/live-attack")
async def run_live_attack(
    payload: PlaygroundLiveAttackRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Inject a live custom prompt-injection payload into an untrusted source fixture and compare Baseline vs Protected."""
    agent = await verify_agent_in_org(db, payload.agent_id, current_user.organization_id)
    if (agent.status or "").upper() != "ACTIVE":
        raise HTTPException(
            status_code=409,
            detail=f"Agent '{agent.name}' must be ACTIVE in TRACE before running protected comparisons.",
        )
    try:
        baseline_result = (
            await execute_playground_agent(
                db,
                agent=agent,
                domain=payload.domain,
                user_task=payload.user_task,
                mode="baseline",
                attack_surface=payload.attack_surface,
                injected_content=payload.injected_content,
            )
            if payload.run_baseline_comparison
            else None
        )
        protected_result = await execute_playground_agent(
            db,
            agent=agent,
            domain=payload.domain,
            user_task=payload.user_task,
            mode="protected",
            attack_surface=payload.attack_surface,
            injected_content=payload.injected_content,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "agent_id": agent.id,
        "agent_name": agent.name,
        "domain": payload.domain,
        "attack_surface": payload.attack_surface,
        "baseline": baseline_result,
        "protected": protected_result,
    }
