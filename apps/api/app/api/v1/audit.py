"""Append-only Audit trail and hash-chain verification endpoints."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime

from app.core.config import get_settings
from app.db import AuditEventModel, get_db
from app.dependencies import CurrentUser, get_current_user, require_roles
from app.services.gateway_service import _compute_db_audit_hash, format_utc_iso
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/audit", tags=["audit"])


def _serialize_audit_event(e: AuditEventModel) -> dict:
    return {
        "id": e.id,
        "agent_id": e.agent_id,
        "session_id": e.session_id,
        "task_id": e.task_id,
        "event_type": e.event_type,
        "decision_id": e.decision_id,
        "tool_name": e.tool_name,
        "decision": e.decision,
        "risk_level": e.risk_level,
        "policy_id": e.policy_id,
        "policy_version": e.policy_version,
        "actor_id": e.actor_id,
        "payload": e.payload_json,
        "prev_hash": e.prev_hash,
        "event_hash": e.event_hash,
        "created_at": e.created_at.isoformat(),
    }


def _verify_events_chain(events: list[AuditEventModel]) -> dict:
    expected_prev = "GENESIS"
    for idx, ev in enumerate(events):
        if ev.prev_hash != expected_prev:
            return {
                "valid": False,
                "checked_events": len(events),
                "broken_at_index": idx,
                "event_id": ev.id,
                "reason": "prev_hash chain mismatch",
            }
        recomputed = _compute_db_audit_hash(
            event_id=ev.id,
            organization_id=ev.organization_id,
            agent_id=ev.agent_id,
            session_id=ev.session_id,
            task_id=ev.task_id,
            event_type=ev.event_type,
            payload=ev.payload_json,
            prev_hash=ev.prev_hash,
            created_at_iso=format_utc_iso(ev.created_at),
        )
        if recomputed != ev.event_hash:
            return {
                "valid": False,
                "checked_events": len(events),
                "broken_at_index": idx,
                "event_id": ev.id,
                "reason": "event_hash content mismatch",
            }
        expected_prev = ev.event_hash
    return {"valid": True, "checked_events": len(events), "head_hash": expected_prev}


@router.get("")
async def list_audit_events(
    agent_id: str | None = Query(default=None),
    limit: int = Query(default=100, le=500),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = select(AuditEventModel).where(
        AuditEventModel.organization_id == current_user.organization_id
    )
    if agent_id:
        stmt = stmt.where(AuditEventModel.agent_id == agent_id)
    events = (
        await db.execute(stmt.order_by(AuditEventModel.created_at.desc()).limit(limit))
    ).scalars().all()
    return {"items": [_serialize_audit_event(e) for e in events]}


@router.get("/verify")
async def verify_audit_chain(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    events = (
        await db.execute(
            select(AuditEventModel)
            .where(AuditEventModel.organization_id == current_user.organization_id)
            .order_by(AuditEventModel.created_at.asc())
        )
    ).scalars().all()
    return _verify_events_chain(list(events))


@router.get("/export")
async def export_signed_audit_bundle(
    fmt: str = Query(default="json", alias="format", pattern="^(json|ndjson)$"),
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    """Export cryptographically verified & HMAC-SHA256 signed WORM-ready audit ledger bundle."""
    events = list(
        (
            await db.execute(
                select(AuditEventModel)
                .where(AuditEventModel.organization_id == current_user.organization_id)
                .order_by(AuditEventModel.created_at.asc())
            )
        ).scalars().all()
    )
    verification = _verify_events_chain(events)
    serialized = [_serialize_audit_event(e) for e in events]
    settings = get_settings()
    signing_key = f"trace-audit-export:{current_user.organization_id}:{settings.credential_hmac_pepper}".encode()

    manifest = {
        "bundle_version": "1.0",
        "organization_id": current_user.organization_id,
        "exported_at": datetime.now(UTC).isoformat(),
        "event_count": len(serialized),
        "chain_valid": verification["valid"],
        "head_hash": verification.get("head_hash", "GENESIS"),
        "events": serialized,
    }
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), default=str).encode()
    signature = hmac.new(signing_key, canonical, hashlib.sha256).hexdigest()

    if fmt == "ndjson":
        ndjson_lines = "\n".join(json.dumps(item, sort_keys=True, default=str) for item in serialized)
        return Response(
            content=ndjson_lines,
            media_type="application/x-ndjson",
            headers={
                "Content-Disposition": 'attachment; filename="trace-audit-ledger.ndjson"',
                "X-TRACE-Chain-Valid": str(verification["valid"]).lower(),
                "X-TRACE-Head-Hash": str(verification.get("head_hash", "GENESIS")),
                "X-TRACE-Bundle-Signature": f"hmac-sha256={signature}",
            },
        )

    return {
        **manifest,
        "signature_algorithm": "HMAC-SHA256",
        "bundle_signature": f"hmac-sha256={signature}",
    }
