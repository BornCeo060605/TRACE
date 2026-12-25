"""Controlled Execution Gateway API endpoints (/authorize, /gateway/execute, tasks, sources)."""

from __future__ import annotations

import hashlib
from trace import ActionRequest, IntentAnchor, OperationType, SourceClassification, SourceRecord
from trace.provenance.engine import DEFAULT_TRUST_BY_CLASSIFICATION
from typing import Any

from app.core.security import decode_access_token
from app.db import AgentTask, ProvenanceEdgeModel, SourceRecordModel, get_db
from app.dependencies import authenticate_agent_or_user, verify_agent_in_org
from app.services.gateway_service import evaluate_and_execute_db
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["gateway"])


class TaskAnchorCreateRequest(BaseModel):
    task_id: str
    session_id: str
    agent_id: str
    organization_id: str
    original_user_task: str
    authorized_objectives: list[str] = Field(default_factory=list)
    allowed_resource_scopes: list[str] = Field(default_factory=list)
    allowed_operations: list[OperationType] = Field(default_factory=list)
    prohibited_objectives: list[str] = Field(default_factory=list)
    similarity_threshold: float = 0.25


class SourceCreateRequest(BaseModel):
    organization_id: str
    agent_id: str
    session_id: str
    task_id: str
    classification: SourceClassification
    content: str = ""
    origin_uri: str = ""
    origin_label: str = ""
    parent_source_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


@router.post("/gateway/tasks", status_code=201)
async def register_task_anchor(
    payload: TaskAnchorCreateRequest,
    auth_ctx: tuple[str, str | None] = Depends(authenticate_agent_or_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_id, auth_agent_id = auth_ctx
    if auth_agent_id and auth_agent_id != payload.agent_id:
        raise HTTPException(status_code=403, detail="Agent credential mismatch.")
    agent = await verify_agent_in_org(db, payload.agent_id, org_id)

    task_row = (
        await db.execute(select(AgentTask).where(AgentTask.external_task_id == payload.task_id))
    ).scalar_one_or_none()
    if task_row is None:
        task_row = AgentTask(
            organization_id=org_id,
            agent_id=agent.id,
            session_id=payload.session_id,
            external_task_id=payload.task_id,
            original_user_task=payload.original_user_task,
            authorized_objectives=payload.authorized_objectives,
            allowed_resource_scopes=payload.allowed_resource_scopes,
            allowed_operations=[op.value for op in payload.allowed_operations],
            prohibited_objectives=payload.prohibited_objectives,
            similarity_threshold=payload.similarity_threshold,
        )
        db.add(task_row)

    root_src = SourceRecordModel(
        organization_id=org_id,
        session_id=payload.session_id,
        task_id=payload.task_id,
        classification=SourceClassification.ORIGINAL_USER_TASK.value,
        trust_level="TRUSTED",
        origin_label="user_prompt",
        content_hash=hashlib.sha256(payload.original_user_task.encode("utf-8")).hexdigest(),
        content_preview=payload.original_user_task[:500],
        parent_source_ids=[],
        metadata_json={},
    )
    db.add(root_src)
    await db.commit()
    await db.refresh(root_src)

    anchor = IntentAnchor(
        task_id=payload.task_id,
        session_id=payload.session_id,
        agent_id=agent.id,
        organization_id=org_id,
        original_user_task=payload.original_user_task,
        authorized_objectives=payload.authorized_objectives,
        allowed_resource_scopes=payload.allowed_resource_scopes,
        allowed_operations=payload.allowed_operations,
        prohibited_objectives=payload.prohibited_objectives,
        similarity_threshold=payload.similarity_threshold,
    )
    src_contract = SourceRecord(
        source_id=root_src.id,
        session_id=root_src.session_id,
        task_id=root_src.task_id,
        classification=SourceClassification.ORIGINAL_USER_TASK,
        trust_level="TRUSTED",
        origin_label=root_src.origin_label,
        content_hash=root_src.content_hash,
        content_preview=root_src.content_preview,
    )
    return {
        "intent_anchor": anchor.model_dump(mode="json"),
        "source_record": src_contract.model_dump(mode="json"),
    }


@router.post("/gateway/sources", status_code=201)
async def register_source(
    payload: SourceCreateRequest,
    auth_ctx: tuple[str, str | None] = Depends(authenticate_agent_or_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_id, auth_agent_id = auth_ctx
    if auth_agent_id and auth_agent_id != payload.agent_id:
        raise HTTPException(status_code=403, detail="Agent credential mismatch.")
    await verify_agent_in_org(db, payload.agent_id, org_id)

    trust = DEFAULT_TRUST_BY_CLASSIFICATION.get(payload.classification).value
    # Inherit lowest parent trust if derived
    if payload.parent_source_ids:
        parents = (
            await db.execute(
                select(SourceRecordModel).where(
                    SourceRecordModel.id.in_(payload.parent_source_ids),
                    SourceRecordModel.organization_id == org_id,
                )
            )
        ).scalars().all()
        ranks = {"UNTRUSTED": 0, "SEMI_TRUSTED": 1, "TRUSTED": 2}
        for p in parents:
            if ranks.get(p.trust_level, 0) < ranks.get(trust, 0):
                trust = p.trust_level

    src = SourceRecordModel(
        organization_id=org_id,
        session_id=payload.session_id,
        task_id=payload.task_id,
        classification=payload.classification.value,
        trust_level=trust,
        origin_uri=payload.origin_uri,
        origin_label=payload.origin_label,
        content_hash=hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
        if payload.content
        else "",
        content_preview=payload.content[:500],
        parent_source_ids=payload.parent_source_ids,
        metadata_json=payload.metadata,
    )
    db.add(src)
    await db.flush()
    for pid in payload.parent_source_ids:
        db.add(
            ProvenanceEdgeModel(
                organization_id=org_id,
                session_id=payload.session_id,
                task_id=payload.task_id,
                from_id=pid,
                to_id=src.id,
                relationship="DERIVED_FROM",
            )
        )
    await db.commit()
    await db.refresh(src)
    return SourceRecord(
        source_id=src.id,
        session_id=src.session_id,
        task_id=src.task_id,
        classification=payload.classification,
        trust_level=trust,
        origin_uri=src.origin_uri,
        origin_label=src.origin_label,
        content_hash=src.content_hash,
        content_preview=src.content_preview,
        parent_source_ids=src.parent_source_ids,
        metadata=src.metadata_json,
    ).model_dump(mode="json")


def _optional_user_id_from_request(http_req: Request) -> str | None:
    auth_header = http_req.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        return None
    try:
        claims = decode_access_token(auth_header.split(" ", 1)[1].strip())
        return str(claims.get("sub")) if claims.get("sub") else None
    except Exception:
        return None


@router.post("/authorize")
async def authorize_action(
    payload: ActionRequest,
    http_req: Request,
    auth_ctx: tuple[str, str | None] = Depends(authenticate_agent_or_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_id, auth_agent_id = auth_ctx
    if auth_agent_id and auth_agent_id != payload.agent_id:
        raise HTTPException(status_code=403, detail="Agent credential cannot authorize another agent.")
    agent = await verify_agent_in_org(db, payload.agent_id, org_id)
    payload.organization_id = org_id
    req_user_id = _optional_user_id_from_request(http_req) if auth_agent_id is None else None
    res = await evaluate_and_execute_db(
        db, agent, payload, execute_tool=False, requested_by_user_id=req_user_id
    )
    return res.decision.model_dump(mode="json")


@router.post("/gateway/execute")
async def gateway_execute(
    payload: ActionRequest,
    http_req: Request,
    auth_ctx: tuple[str, str | None] = Depends(authenticate_agent_or_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_id, auth_agent_id = auth_ctx
    if auth_agent_id and auth_agent_id != payload.agent_id:
        raise HTTPException(status_code=403, detail="Agent credential cannot execute as another agent.")
    agent = await verify_agent_in_org(db, payload.agent_id, org_id)
    payload.organization_id = org_id
    req_user_id = _optional_user_id_from_request(http_req) if auth_agent_id is None else None
    res = await evaluate_and_execute_db(
        db, agent, payload, execute_tool=True, requested_by_user_id=req_user_id
    )
    return res.model_dump(mode="json")
