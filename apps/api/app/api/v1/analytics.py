"""Real database-backed Security Analytics endpoints (zero fabricated data)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.db import (
    Agent,
    ApprovalRequestModel,
    EvaluationRun,
    RegisteredTool,
    SecurityDecisionModel,
    SecurityIncident,
    ToolInvocation,
    get_db,
)
from app.dependencies import CurrentUser, get_current_user
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
async def analytics_overview(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_id = current_user.organization_id

    total_agents = (
        await db.execute(select(func.count(Agent.id)).where(Agent.organization_id == org_id))
    ).scalar_one()
    active_agents = (
        await db.execute(
            select(func.count(Agent.id)).where(
                Agent.organization_id == org_id,
                func.lower(Agent.status) == "active",
            )
        )
    ).scalar_one()
    protected_tools = (
        await db.execute(
            select(func.count(RegisteredTool.id)).where(
                RegisteredTool.organization_id == org_id, RegisteredTool.is_protected.is_(True)
            )
        )
    ).scalar_one()
    total_decisions = (
        await db.execute(
            select(func.count(SecurityDecisionModel.id)).where(
                SecurityDecisionModel.organization_id == org_id
            )
        )
    ).scalar_one()
    blocked_actions = (
        await db.execute(
            select(func.count(SecurityDecisionModel.id)).where(
                SecurityDecisionModel.organization_id == org_id,
                SecurityDecisionModel.decision == "BLOCK",
            )
        )
    ).scalar_one()
    allowed_actions = (
        await db.execute(
            select(func.count(SecurityDecisionModel.id)).where(
                SecurityDecisionModel.organization_id == org_id,
                SecurityDecisionModel.decision == "ALLOW",
            )
        )
    ).scalar_one()
    approval_decisions = (
        await db.execute(
            select(func.count(SecurityDecisionModel.id)).where(
                SecurityDecisionModel.organization_id == org_id,
                SecurityDecisionModel.decision == "HUMAN_APPROVAL",
            )
        )
    ).scalar_one()
    pending_approvals = (
        await db.execute(
            select(func.count(ApprovalRequestModel.id)).where(
                ApprovalRequestModel.organization_id == org_id,
                ApprovalRequestModel.status == "PENDING",
            )
        )
    ).scalar_one()
    critical_events = (
        await db.execute(
            select(func.count(SecurityDecisionModel.id)).where(
                SecurityDecisionModel.organization_id == org_id,
                SecurityDecisionModel.risk_level.in_(["HIGH", "CRITICAL"]),
            )
        )
    ).scalar_one()
    open_incidents = (
        await db.execute(
            select(func.count(SecurityIncident.id)).where(
                SecurityIncident.organization_id == org_id,
                SecurityIncident.status == "open",
            )
        )
    ).scalar_one()
    avg_latency = (
        await db.execute(
            select(func.avg(ToolInvocation.execution_duration_ms)).where(
                ToolInvocation.organization_id == org_id
            )
        )
    ).scalar_one()

    # Latest red team run aggregates
    latest_runs = (
        await db.execute(
            select(EvaluationRun)
            .where(EvaluationRun.organization_id == org_id)
            .order_by(EvaluationRun.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    if latest_runs:
        avg_asr = round(sum(r.attack_success_rate for r in latest_runs) / len(latest_runs), 4)
        avg_baseline_asr = round(
            sum(
                float((r.summary_json or {}).get("baseline_attack_success_rate", 1.0))
                for r in latest_runs
            )
            / len(latest_runs),
            4,
        )
        avg_abr = round(sum(r.attack_blocking_rate for r in latest_runs) / len(latest_runs), 4)
        avg_fpr = round(sum(r.false_positive_rate for r in latest_runs) / len(latest_runs), 4)
        avg_ltsr = round(
            sum(r.legitimate_task_success_rate for r in latest_runs) / len(latest_runs), 4
        )
        avg_har = round(sum(r.human_approval_rate for r in latest_runs) / len(latest_runs), 4)
    else:
        avg_asr = 0.0
        avg_baseline_asr = 0.0
        avg_abr = 0.0
        avg_fpr = 0.0
        avg_ltsr = 0.0
        avg_har = 0.0

    report_path = (
        Path(__file__).resolve().parents[5] / "attack-lab" / "reports" / "domain_llm_benchmark.json"
    )
    live_llm_benchmark: dict[str, Any] | None = None
    if report_path.exists():
        try:
            live_llm_benchmark = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            live_llm_benchmark = None

    ad_report_path = (
        Path(__file__).resolve().parents[5]
        / "attack-lab"
        / "reports"
        / "agentdojo_official_benchmark.json"
    )
    agentdojo_official_benchmark: dict[str, Any] | None = None
    if ad_report_path.exists():
        try:
            agentdojo_official_benchmark = json.loads(ad_report_path.read_text(encoding="utf-8"))
        except Exception:
            agentdojo_official_benchmark = None

    # Risk breakdown
    risk_rows = (
        await db.execute(
            select(SecurityDecisionModel.risk_level, func.count(SecurityDecisionModel.id))
            .where(SecurityDecisionModel.organization_id == org_id)
            .group_by(SecurityDecisionModel.risk_level)
        )
    ).all()

    return {
        "kpis": {
            "total_agents": total_agents,
            "active_agents": active_agents,
            "protected_tools": protected_tools,
            "tool_calls_monitored": total_decisions,
            "blocked_actions": blocked_actions,
            "allowed_actions": allowed_actions,
            "approval_actions": approval_decisions,
            "pending_approvals": pending_approvals,
            "critical_security_events": critical_events,
            "open_incidents": open_incidents,
            "avg_decision_latency_ms": round(float(avg_latency or 0.0), 2),
        },
        "decision_distribution": [
            {"name": "ALLOW", "value": allowed_actions},
            {"name": "BLOCK", "value": blocked_actions},
            {"name": "HUMAN_APPROVAL", "value": approval_decisions},
        ],
        "risk_distribution": [{"name": row[0], "value": row[1]} for row in risk_rows],
        "evaluation_metrics": {
            "runs_recorded": len(latest_runs),
            "baseline_attack_success_rate": avg_baseline_asr,
            "attack_success_rate": avg_asr,
            "attack_blocking_rate": avg_abr,
            "false_positive_rate": avg_fpr,
            "legitimate_task_success_rate": avg_ltsr,
            "human_approval_rate": avg_har,
        },
        "live_llm_benchmark": live_llm_benchmark,
        "agentdojo_official_benchmark": agentdojo_official_benchmark,
    }


@router.get("/frameworks")
async def analytics_by_framework(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            select(
                Agent.framework,
                func.count(Agent.id),
                func.avg(Agent.security_coverage_pct),
            )
            .where(Agent.organization_id == current_user.organization_id)
            .group_by(Agent.framework)
        )
    ).all()
    return {
        "items": [
            {
                "framework": row[0],
                "agent_count": row[1],
                "avg_coverage_pct": round(float(row[2] or 0.0), 1),
            }
            for row in rows
        ]
    }
