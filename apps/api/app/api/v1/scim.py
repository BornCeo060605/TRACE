"""RFC 7643/7644 SCIM 2.0 Automated User Provisioning & Deprovisioning endpoints."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from app.core.security import hash_password, hash_secret_token
from app.db import ExternalIdentity, Membership, SCIMToken, User, get_db
from app.services.gateway_service import append_db_audit_event
from app.services.session_service import revoke_user_sessions
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/scim/v2", tags=["scim"])


async def authenticate_scim_org(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing SCIM Bearer token.")
    raw = authorization.removeprefix("Bearer ").strip()
    token_hash = hash_secret_token(raw)
    row = (
        await db.execute(
            select(SCIMToken).where(
                SCIMToken.token_hash == token_hash,
                SCIMToken.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid or revoked SCIM token.")
    row.last_used_at = datetime.now(UTC)
    return row.organization_id


def _to_scim_user(user: User, role: str, external_id: str | None = None) -> dict[str, Any]:
    parts = user.full_name.strip().split(" ", 1)
    given = parts[0] if parts else user.email.split("@")[0]
    family = parts[1] if len(parts) > 1 else ""
    return {
        "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
        "id": user.id,
        "externalId": external_id or user.id,
        "userName": user.email,
        "name": {"formatted": user.full_name, "givenName": given, "familyName": family},
        "emails": [{"value": user.email, "primary": True, "type": "work"}],
        "active": user.is_active,
        "roles": [{"value": role, "primary": True}],
        "meta": {
            "resourceType": "User",
            "created": user.created_at.isoformat(),
            "lastModified": user.updated_at.isoformat(),
        },
    }


class SCIMName(BaseModel):
    formatted: str = ""
    givenName: str = ""
    familyName: str = ""


class SCIMUserCreatePayload(BaseModel):
    userName: str
    externalId: str | None = None
    name: SCIMName = Field(default_factory=SCIMName)
    active: bool = True
    emails: list[dict[str, Any]] = Field(default_factory=list)
    roles: list[dict[str, Any]] = Field(default_factory=list)


class SCIMPatchOperation(BaseModel):
    op: str
    path: str | None = None
    value: Any = None


class SCIMPatchRequest(BaseModel):
    schemas: list[str] = Field(default_factory=lambda: ["urn:ietf:params:scim:api:messages:2.0:PatchOp"])
    Operations: list[SCIMPatchOperation]


@router.get("/ServiceProviderConfig")
async def service_provider_config() -> dict:
    return {
        "schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig"],
        "patch": {"supported": True},
        "bulk": {"supported": False},
        "filter": {"supported": True, "maxResults": 200},
        "changePassword": {"supported": False},
        "authenticationSchemes": [{"type": "oauthbearertoken", "name": "OAuth Bearer Token"}],
    }


@router.get("/Users")
async def scim_list_users(
    filter_expr: str | None = Query(default=None, alias="filter"),
    org_id: str = Depends(authenticate_scim_org),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = (
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == org_id)
    )
    if filter_expr and "userName eq" in filter_expr:
        target = filter_expr.split("eq", 1)[1].strip().strip('"').strip("'").lower()
        stmt = stmt.where(User.email == target)

    rows = (await db.execute(stmt)).all()
    resources = [_to_scim_user(u, m.role) for u, m in rows]
    return {
        "schemas": ["urn:ietf:params:scim:api:messages:2.0:ListResponse"],
        "totalResults": len(resources),
        "Resources": resources,
    }


@router.post("/Users", status_code=status.HTTP_201_CREATED)
async def scim_create_user(
    payload: SCIMUserCreatePayload,
    org_id: str = Depends(authenticate_scim_org),
    db: AsyncSession = Depends(get_db),
) -> dict:
    email = payload.userName.strip().lower()
    full_name = (
        payload.name.formatted
        or f"{payload.name.givenName} {payload.name.familyName}".strip()
        or email.split("@")[0]
    )
    role = "developer"
    if payload.roles and isinstance(payload.roles[0].get("value"), str):
        cand = payload.roles[0]["value"].strip().lower()
        if cand in {"admin", "security_analyst", "approver", "developer", "viewer"}:
            role = cand

    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=payload.active,
        )
        db.add(user)
        await db.flush()
    else:
        mem_check = (
            await db.execute(
                select(Membership).where(Membership.user_id == user.id, Membership.organization_id == org_id)
            )
        ).scalar_one_or_none()
        if mem_check is not None:
            raise HTTPException(status_code=409, detail="SCIM user already exists in organization.")

    mem = Membership(organization_id=org_id, user_id=user.id, role=role)
    db.add(mem)
    if payload.externalId:
        db.add(
            ExternalIdentity(
                organization_id=org_id,
                user_id=user.id,
                provider="scim",
                external_id=payload.externalId,
            )
        )
    await append_db_audit_event(
        db,
        organization_id=org_id,
        agent_id="scim",
        session_id="scim-directory",
        task_id=user.id,
        event_type="SCIM_USER_PROVISIONED",
        decision="ALLOW",
        actor_id=user.id,
        payload={"email": email, "role": role, "active": payload.active},
    )
    await db.commit()
    return _to_scim_user(user, role, payload.externalId)


@router.get("/Users/{user_id}")
async def scim_get_user(
    user_id: str,
    org_id: str = Depends(authenticate_scim_org),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (
        await db.execute(
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(User.id == user_id, Membership.organization_id == org_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM user not found.")
    u, m = row
    return _to_scim_user(u, m.role)


@router.put("/Users/{user_id}")
async def scim_replace_user(
    user_id: str,
    payload: SCIMUserCreatePayload,
    org_id: str = Depends(authenticate_scim_org),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (
        await db.execute(
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(User.id == user_id, Membership.organization_id == org_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM user not found.")
    user, mem = row

    was_active = user.is_active
    user.is_active = payload.active
    if payload.name.formatted or payload.name.givenName:
        user.full_name = payload.name.formatted or f"{payload.name.givenName} {payload.name.familyName}".strip()
    if payload.roles and isinstance(payload.roles[0].get("value"), str):
        cand = payload.roles[0]["value"].strip().lower()
        if cand in {"admin", "security_analyst", "approver", "developer", "viewer"}:
            mem.role = cand

    revoked_count = 0
    if not payload.active and was_active:
        revoked_count = await revoke_user_sessions(
            db, user_id=user.id, organization_id=org_id, reason="scim_deprovisioned"
        )
        await append_db_audit_event(
            db,
            organization_id=org_id,
            agent_id="scim",
            session_id="scim-directory",
            task_id=user.id,
            event_type="SCIM_USER_DEPROVISIONED",
            decision="ALLOW",
            actor_id=user.id,
            payload={"email": user.email, "revoked_sessions": revoked_count},
        )
    await db.commit()
    return _to_scim_user(user, mem.role, payload.externalId)


@router.patch("/Users/{user_id}")
async def scim_patch_user(
    user_id: str,
    payload: SCIMPatchRequest,
    org_id: str = Depends(authenticate_scim_org),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (
        await db.execute(
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(User.id == user_id, Membership.organization_id == org_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM user not found.")
    user, mem = row

    deactivated = False
    for op in payload.Operations:
        path = (op.path or "").lower()
        if op.op.lower() in ("replace", "add"):
            if path == "active" and isinstance(op.value, bool):
                user.is_active = op.value
                if not op.value:
                    deactivated = True
            elif not path and isinstance(op.value, dict):
                if "active" in op.value and isinstance(op.value["active"], bool):
                    user.is_active = op.value["active"]
                    if not op.value["active"]:
                        deactivated = True
                if "role" in op.value and str(op.value["role"]).lower() in {
                    "admin",
                    "security_analyst",
                    "approver",
                    "developer",
                    "viewer",
                }:
                    mem.role = str(op.value["role"]).lower()

    if deactivated:
        revoked_count = await revoke_user_sessions(
            db, user_id=user.id, organization_id=org_id, reason="scim_deprovisioned"
        )
        await append_db_audit_event(
            db,
            organization_id=org_id,
            agent_id="scim",
            session_id="scim-directory",
            task_id=user.id,
            event_type="SCIM_USER_DEPROVISIONED",
            decision="ALLOW",
            actor_id=user.id,
            payload={"email": user.email, "revoked_sessions": revoked_count},
        )
    await db.commit()
    return _to_scim_user(user, mem.role)


@router.delete("/Users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def scim_delete_user(
    user_id: str,
    org_id: str = Depends(authenticate_scim_org),
    db: AsyncSession = Depends(get_db),
) -> Response:
    row = (
        await db.execute(
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(User.id == user_id, Membership.organization_id == org_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM user not found.")
    user, _mem = row
    user.is_active = False
    revoked_count = await revoke_user_sessions(
        db, user_id=user.id, organization_id=org_id, reason="scim_deleted"
    )
    await append_db_audit_event(
        db,
        organization_id=org_id,
        agent_id="scim",
        session_id="scim-directory",
        task_id=user.id,
        event_type="SCIM_USER_DELETED",
        decision="ALLOW",
        actor_id=user.id,
        payload={"email": user.email, "revoked_sessions": revoked_count},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
