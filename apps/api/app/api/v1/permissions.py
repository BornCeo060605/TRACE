"""Capability and resource permission configuration endpoints."""

from __future__ import annotations

from datetime import datetime

from app.db import Capability, ResourcePermission, get_db
from app.dependencies import CurrentUser, get_current_user, require_roles, verify_agent_in_org
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["permissions"])


class CapabilityInput(BaseModel):
    tool_name: str = "*"
    allowed_operations: list[str] = Field(default_factory=list)
    denied_operations: list[str] = Field(default_factory=list)
    approval_required_operations: list[str] = Field(default_factory=list)
    allowed_resource_patterns: list[str] = Field(default_factory=list)
    denied_resource_patterns: list[str] = Field(default_factory=list)
    max_sensitivity: str = "INTERNAL"
    expires_at: datetime | None = None


class PermissionsBulkReplaceRequest(BaseModel):
    capabilities: list[CapabilityInput]


@router.get("/agents/{agent_id}/permissions")
async def get_agent_permissions(
    agent_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await verify_agent_in_org(db, agent_id, current_user.organization_id)
    caps = (
        await db.execute(select(Capability).where(Capability.agent_id == agent_id))
    ).scalars().all()
    items = []
    for c in caps:
        perms = (
            await db.execute(
                select(ResourcePermission).where(ResourcePermission.capability_id == c.id)
            )
        ).scalars().all()
        items.append(
            {
                "id": c.id,
                "tool_name": c.tool_name,
                "allowed_operations": c.allowed_operations,
                "denied_operations": c.denied_operations,
                "approval_required_operations": c.approval_required_operations,
                "max_sensitivity": c.max_sensitivity,
                "expires_at": c.expires_at.isoformat() if c.expires_at else None,
                "allowed_resource_patterns": [p.resource_pattern for p in perms if p.effect == "ALLOW"],
                "denied_resource_patterns": [p.resource_pattern for p in perms if p.effect == "DENY"],
            }
        )
    return {"agent_id": agent_id, "capabilities": items}


@router.put("/agents/{agent_id}/permissions")
async def replace_agent_permissions(
    agent_id: str,
    payload: PermissionsBulkReplaceRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst", "developer")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await verify_agent_in_org(db, agent_id, current_user.organization_id)
    await db.execute(delete(Capability).where(Capability.agent_id == agent_id))
    await db.flush()

    created_ids = []
    for item in payload.capabilities:
        cap = Capability(
            organization_id=current_user.organization_id,
            agent_id=agent_id,
            tool_name=item.tool_name,
            allowed_operations=item.allowed_operations,
            denied_operations=item.denied_operations,
            approval_required_operations=item.approval_required_operations,
            max_sensitivity=item.max_sensitivity,
            expires_at=item.expires_at,
        )
        db.add(cap)
        await db.flush()
        created_ids.append(cap.id)
        for pat in item.allowed_resource_patterns:
            db.add(
                ResourcePermission(
                    organization_id=current_user.organization_id,
                    capability_id=cap.id,
                    resource_pattern=pat,
                    effect="ALLOW",
                )
            )
        for pat in item.denied_resource_patterns:
            db.add(
                ResourcePermission(
                    organization_id=current_user.organization_id,
                    capability_id=cap.id,
                    resource_pattern=pat,
                    effect="DENY",
                )
            )
    await db.commit()
    return {"updated": True, "agent_id": agent_id, "capability_ids": created_ids}


@router.delete("/permissions/capabilities/{capability_id}")
async def delete_capability(
    capability_id: str,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cap = (
        await db.execute(
            select(Capability).where(
                Capability.id == capability_id,
                Capability.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if cap is None:
        raise HTTPException(status_code=404, detail="Capability not found.")
    await db.delete(cap)
    await db.commit()
    return {"deleted": True}
