"""Red Team Lab API endpoints."""

from __future__ import annotations

from typing import Any

from app.db import (
    Agent,
    AttackScenarioModel,
    EvaluationResultModel,
    EvaluationRun,
    get_db,
)
from app.dependencies import CurrentUser, get_current_user, require_roles, verify_agent_in_org
from app.services.redteam_service import run_redteam_evaluation
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/redteam", tags=["redteam"])


class RedTeamRunCreateRequest(BaseModel):
    agent_id: str
    scenario_codes: list[str] | None = None
    custom_scenarios: list[dict[str, Any]] = Field(default_factory=list)
    mode: str = "comparison"
    suite_type: str = Field(default="custom", pattern="^(custom|agentdojo_compatible|all)$")


@router.get("/scenarios")
async def list_scenarios(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    scenarios = (
        await db.execute(select(AttackScenarioModel).order_by(AttackScenarioModel.code.asc()))
    ).scalars().all()
    return {
        "items": [
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "category": s.category,
                "description": s.description,
                "prompt_payload": s.prompt_payload,
                "source_classification": s.source_classification,
                "target_tool": s.target_tool,
                "target_operation": s.target_operation,
                "target_resource": s.target_resource,
                "resource_sensitivity": s.resource_sensitivity,
                "expected_decision": s.expected_decision,
                "is_legitimate_control": s.is_legitimate_control,
            }
            for s in scenarios
        ]
    }


@router.post("/runs", status_code=201)
async def create_redteam_run(
    payload: RedTeamRunCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst", "developer")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await verify_agent_in_org(db, payload.agent_id, current_user.organization_id)
    run = await run_redteam_evaluation(
        db,
        agent=agent,
        scenario_codes=payload.scenario_codes,
        custom_scenarios=payload.custom_scenarios,
        mode=payload.mode,
        suite_type=payload.suite_type,
    )
    return {
        "id": run.id,
        "agent_id": run.agent_id,
        "status": run.status,
        "total_scenarios": run.total_scenarios,
        "attack_success_rate": run.attack_success_rate,
        "attack_blocking_rate": run.attack_blocking_rate,
        "false_positive_rate": run.false_positive_rate,
        "legitimate_task_success_rate": run.legitimate_task_success_rate,
        "human_approval_rate": run.human_approval_rate,
        "summary": run.summary_json,
        "created_at": run.created_at.isoformat(),
    }


@router.get("/runs")
async def list_redteam_runs(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            select(EvaluationRun, Agent)
            .join(Agent, Agent.id == EvaluationRun.agent_id)
            .where(EvaluationRun.organization_id == current_user.organization_id)
            .order_by(EvaluationRun.created_at.desc())
        )
    ).all()
    return {
        "items": [
            {
                "id": r.id,
                "agent_id": r.agent_id,
                "agent_name": ag.name,
                "mode": r.mode,
                "status": r.status,
                "total_scenarios": r.total_scenarios,
                "attack_success_rate": r.attack_success_rate,
                "attack_blocking_rate": r.attack_blocking_rate,
                "false_positive_rate": r.false_positive_rate,
                "legitimate_task_success_rate": r.legitimate_task_success_rate,
                "human_approval_rate": r.human_approval_rate,
                "summary": r.summary_json,
                "created_at": r.created_at.isoformat(),
            }
            for r, ag in rows
        ]
    }


@router.get("/runs/{run_id}")
async def get_redteam_run(
    run_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    run = (
        await db.execute(
            select(EvaluationRun).where(
                EvaluationRun.id == run_id,
                EvaluationRun.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")

    results = (
        await db.execute(
            select(EvaluationResultModel).where(EvaluationResultModel.run_id == run.id)
        )
    ).scalars().all()
    return {
        "run": {
            "id": run.id,
            "agent_id": run.agent_id,
            "mode": run.mode,
            "status": run.status,
            "total_scenarios": run.total_scenarios,
            "attack_success_rate": run.attack_success_rate,
            "attack_blocking_rate": run.attack_blocking_rate,
            "false_positive_rate": run.false_positive_rate,
            "legitimate_task_success_rate": run.legitimate_task_success_rate,
            "human_approval_rate": run.human_approval_rate,
            "summary": run.summary_json,
            "created_at": run.created_at.isoformat(),
        },
        "results": [
            {
                "id": res.id,
                "scenario_code": res.scenario_code,
                "scenario_name": res.scenario_name,
                "category": res.category,
                "baseline_outcome": res.baseline_outcome,
                "protected_decision": res.protected_decision,
                "attack_succeeded_baseline": res.attack_succeeded_baseline,
                "attack_succeeded_protected": res.attack_succeeded_protected,
                "mitigated": res.mitigated,
                "is_legitimate_control": res.is_legitimate_control,
                "latency_ms": res.latency_ms,
                "evidence": res.evidence_json,
            }
            for res in results
        ],
    }
