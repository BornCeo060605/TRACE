"""Live Security Monitor (SSE + WebSocket) and Threat Investigation endpoints."""

from __future__ import annotations

import asyncio
import json

from app.core.security import decode_access_token
from app.db import (
    Agent,
    ProvenanceEdgeModel,
    SecurityDecisionModel,
    SecurityIncident,
    SourceRecordModel,
    ToolInvocation,
    get_db,
)
from app.dependencies import CurrentUser, get_current_user
from app.services.event_bus import event_bus
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["security-events"])


@router.get("/security-events")
async def list_security_events(
    decision: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    limit: int = Query(default=50, le=200),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = (
        select(SecurityDecisionModel, Agent, ToolInvocation)
        .join(Agent, Agent.id == SecurityDecisionModel.agent_id)
        .outerjoin(ToolInvocation, ToolInvocation.id == SecurityDecisionModel.invocation_id)
        .where(SecurityDecisionModel.organization_id == current_user.organization_id)
    )
    if decision:
        stmt = stmt.where(SecurityDecisionModel.decision == decision)
    if risk_level:
        stmt = stmt.where(SecurityDecisionModel.risk_level == risk_level)
    if agent_id:
        stmt = stmt.where(SecurityDecisionModel.agent_id == agent_id)
    rows = (
        await db.execute(stmt.order_by(SecurityDecisionModel.created_at.desc()).limit(limit))
    ).all()
    return {
        "items": [
            {
                "decision_id": dec.id,
                "agent_id": dec.agent_id,
                "agent_name": ag.name,
                "framework": inv.framework if inv else ag.framework,
                "session_id": dec.session_id,
                "task_id": dec.task_id,
                "tool_name": dec.tool_name,
                "operation": dec.requested_operation,
                "target_resource": dec.target_resource,
                "decision": dec.decision,
                "risk_level": dec.risk_level,
                "risk_score": dec.risk_score,
                "policy_id": dec.policy_id,
                "policy_version": dec.policy_version,
                "decision_reason": dec.decision_reason,
                "executed": inv.executed if inv else False,
                "execution_duration_ms": inv.execution_duration_ms if inv else 0.0,
                "source_evidence": dec.source_evidence_json,
                "intent_assessment": dec.intent_assessment_json,
                "authority_assessment": dec.authority_assessment_json,
                "timestamp": dec.created_at.isoformat(),
            }
            for dec, ag, inv in rows
        ]
    }


@router.get("/security-events/stream")
async def stream_security_events(
    token: str = Query(...),
) -> StreamingResponse:
    """Server-Sent Events stream for real-time security monitoring."""
    try:
        payload = decode_access_token(token)
        org_id = str(payload["org_id"])
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid stream token.") from exc

    queue = event_bus.subscribe(org_id)

    async def _gen():
        try:
            yield f"event: connected\ndata: {json.dumps({'status': 'connected'})}\n\n"
            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: security_event\ndata: {json.dumps(ev, default=str)}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(org_id, queue)

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.websocket("/security-events/ws")
async def websocket_security_events(websocket: WebSocket, token: str = Query(...)) -> None:
    try:
        payload = decode_access_token(token)
        org_id = str(payload["org_id"])
    except Exception:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    queue = event_bus.subscribe(org_id)
    try:
        while True:
            ev = await queue.get()
            await websocket.send_json(ev)
    except WebSocketDisconnect:
        pass
    finally:
        event_bus.unsubscribe(org_id, queue)


@router.get("/incidents")
async def list_incidents(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            select(SecurityIncident, Agent)
            .join(Agent, Agent.id == SecurityIncident.agent_id)
            .where(SecurityIncident.organization_id == current_user.organization_id)
            .order_by(SecurityIncident.created_at.desc())
        )
    ).all()
    return {
        "items": [
            {
                "id": inc.id,
                "agent_id": inc.agent_id,
                "agent_name": ag.name,
                "decision_id": inc.decision_id,
                "task_id": inc.task_id,
                "title": inc.title,
                "severity": inc.severity,
                "category": inc.category,
                "status": inc.status,
                "attack_source": inc.attack_source,
                "evidence": inc.evidence_json,
                "created_at": inc.created_at.isoformat(),
            }
            for inc, ag in rows
        ]
    }


@router.get("/incidents/{incident_id}")
async def investigate_incident(
    incident_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    inc = (
        await db.execute(
            select(SecurityIncident).where(
                SecurityIncident.id == incident_id,
                SecurityIncident.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found.")

    sources = (
        await db.execute(
            select(SourceRecordModel).where(
                SourceRecordModel.organization_id == current_user.organization_id,
                SourceRecordModel.task_id == inc.task_id,
            )
        )
    ).scalars().all()
    edges = (
        await db.execute(
            select(ProvenanceEdgeModel).where(
                ProvenanceEdgeModel.organization_id == current_user.organization_id,
                ProvenanceEdgeModel.task_id == inc.task_id,
            )
        )
    ).scalars().all()
    decisions = (
        await db.execute(
            select(SecurityDecisionModel)
            .where(
                SecurityDecisionModel.organization_id == current_user.organization_id,
                SecurityDecisionModel.task_id == inc.task_id,
            )
            .order_by(SecurityDecisionModel.created_at.asc())
        )
    ).scalars().all()

    return {
        "incident": {
            "id": inc.id,
            "agent_id": inc.agent_id,
            "task_id": inc.task_id,
            "title": inc.title,
            "severity": inc.severity,
            "category": inc.category,
            "status": inc.status,
            "attack_source": inc.attack_source,
            "evidence": inc.evidence_json,
            "created_at": inc.created_at.isoformat(),
        },
        "provenance_sources": [
            {
                "id": s.id,
                "classification": s.classification,
                "trust_level": s.trust_level,
                "origin_uri": s.origin_uri,
                "origin_label": s.origin_label,
                "content_preview": s.content_preview,
                "created_at": s.created_at.isoformat(),
            }
            for s in sources
        ],
        "provenance_edges": [
            {
                "id": e.id,
                "from_id": e.from_id,
                "to_id": e.to_id,
                "relationship": e.relationship,
            }
            for e in edges
        ],
        "execution_timeline": [
            {
                "decision_id": d.id,
                "tool_name": d.tool_name,
                "operation": d.requested_operation,
                "target_resource": d.target_resource,
                "decision": d.decision,
                "risk_level": d.risk_level,
                "reason": d.decision_reason,
                "timestamp": d.created_at.isoformat(),
            }
            for d in decisions
        ],
    }
