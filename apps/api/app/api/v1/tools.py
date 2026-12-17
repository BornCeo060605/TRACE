"""Tool registration, schemas, and agent tool assignment endpoints."""

from __future__ import annotations

from typing import Any

from app.db import (
    AgentToolAssignment,
    Capability,
    RegisteredTool,
    ToolInvocation,
    ToolSchema,
    get_db,
)
from app.dependencies import CurrentUser, get_current_user, require_roles, verify_agent_in_org
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["tools"])


class ToolCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    description: str = ""
    category: str = "custom"
    execution_type: str = "sdk_wrapped"
    external_service: str = ""
    resource_scope: str = "*"
    allowed_operations: list[str] = Field(default_factory=lambda: ["READ"])
    sensitivity_level: str = "INTERNAL"
    requires_approval: bool = False
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})
    agent_id: str | None = None


@router.post("/tools", status_code=201)
async def create_tool(
    payload: ToolCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    existing = (
        await db.execute(
            select(RegisteredTool).where(
                RegisteredTool.organization_id == current_user.organization_id,
                RegisteredTool.name == payload.name,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        tool = RegisteredTool(
            organization_id=current_user.organization_id,
            name=payload.name,
            description=payload.description,
            category=payload.category,
            execution_type=payload.execution_type,
            external_service=payload.external_service,
            resource_scope=payload.resource_scope,
            allowed_operations=payload.allowed_operations,
            sensitivity_level=payload.sensitivity_level,
            requires_approval=payload.requires_approval,
            connection_status="connected",
            is_protected=True,
        )
        db.add(tool)
        await db.flush()
        db.add(ToolSchema(tool_id=tool.id, version="1.0.0", json_schema=payload.input_schema))
    else:
        tool = existing

    if payload.agent_id:
        await verify_agent_in_org(db, payload.agent_id, current_user.organization_id)
        link = (
            await db.execute(
                select(AgentToolAssignment).where(
                    AgentToolAssignment.agent_id == payload.agent_id,
                    AgentToolAssignment.tool_id == tool.id,
                )
            )
        ).scalar_one_or_none()
        if link is None:
            db.add(
                AgentToolAssignment(
                    organization_id=current_user.organization_id,
                    agent_id=payload.agent_id,
                    tool_id=tool.id,
                    protection_status="protected",
                )
            )

    await db.commit()
    await db.refresh(tool)
    return {
        "id": tool.id,
        "name": tool.name,
        "description": tool.description,
        "category": tool.category,
        "execution_type": tool.execution_type,
        "external_service": tool.external_service,
        "resource_scope": tool.resource_scope,
        "allowed_operations": tool.allowed_operations,
        "sensitivity_level": tool.sensitivity_level,
        "requires_approval": tool.requires_approval,
        "connection_status": tool.connection_status,
        "is_protected": tool.is_protected,
    }


@router.get("/tools")
async def list_tools(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tools = (
        await db.execute(
            select(RegisteredTool).where(
                RegisteredTool.organization_id == current_user.organization_id
            )
        )
    ).scalars().all()
    items = []
    for t in tools:
        inv_count = (
            await db.execute(
                select(func.count(ToolInvocation.id)).where(
                    ToolInvocation.organization_id == current_user.organization_id,
                    ToolInvocation.tool_name == t.name,
                )
            )
        ).scalar_one()
        schema = (
            await db.execute(select(ToolSchema).where(ToolSchema.tool_id == t.id).limit(1))
        ).scalar_one_or_none()
        items.append(
            {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "category": t.category,
                "execution_type": t.execution_type,
                "external_service": t.external_service,
                "resource_scope": t.resource_scope,
                "allowed_operations": t.allowed_operations,
                "sensitivity_level": t.sensitivity_level,
                "requires_approval": t.requires_approval,
                "connection_status": t.connection_status,
                "is_protected": t.is_protected,
                "invocation_count": inv_count,
                "input_schema": schema.json_schema if schema else {"type": "object"},
            }
        )
    return {"items": items}


@router.post("/agents/{agent_id}/tools/{tool_id}/assign")
async def assign_tool_to_agent(
    agent_id: str,
    tool_id: str,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await verify_agent_in_org(db, agent_id, current_user.organization_id)
    exists = (
        await db.execute(
            select(AgentToolAssignment).where(
                AgentToolAssignment.agent_id == agent_id,
                AgentToolAssignment.tool_id == tool_id,
            )
        )
    ).scalar_one_or_none()
    if exists is None:
        db.add(
            AgentToolAssignment(
                organization_id=current_user.organization_id,
                agent_id=agent_id,
                tool_id=tool_id,
                protection_status="protected",
            )
        )
        await db.commit()
    return {"assigned": True, "agent_id": agent_id, "tool_id": tool_id}


@router.delete("/agents/{agent_id}/tools/{tool_id}")
async def unassign_tool_from_agent(
    agent_id: str,
    tool_id: str,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await verify_agent_in_org(db, agent_id, current_user.organization_id)
    tool = (
        await db.execute(
            select(RegisteredTool).where(
                RegisteredTool.id == tool_id,
                RegisteredTool.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if tool is None:
        raise HTTPException(status_code=404, detail="Tool not found.")

    await db.execute(
        delete(AgentToolAssignment).where(
            AgentToolAssignment.agent_id == agent_id,
            AgentToolAssignment.tool_id == tool_id,
        )
    )
    await db.execute(
        delete(Capability).where(
            Capability.agent_id == agent_id,
            Capability.tool_name == tool.name,
        )
    )
    await db.commit()
    return {"unassigned": True, "agent_id": agent_id, "tool_id": tool_id, "tool_name": tool.name}


@router.delete("/tools/{tool_id}")
async def delete_tool(
    tool_id: str,
    current_user: CurrentUser = Depends(require_roles("admin", "developer", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tool = (
        await db.execute(
            select(RegisteredTool).where(
                RegisteredTool.id == tool_id,
                RegisteredTool.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if tool is None:
        raise HTTPException(status_code=404, detail="Tool not found.")

    await db.execute(
        delete(Capability).where(
            Capability.organization_id == current_user.organization_id,
            Capability.tool_name == tool.name,
        )
    )
    await db.delete(tool)
    await db.commit()
    return {"deleted": True, "tool_id": tool_id, "tool_name": tool.name}
