"""Authentication, RBAC, and multi-tenant authorization dependencies."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token, hash_agent_credential
from app.db import Agent, IntegrationCredential, Membership, User, UserSession, get_db


@dataclass
class CurrentUser:
    user_id: str
    email: str
    full_name: str
    organization_id: str
    role: str
    session_id: str | None = None
    mfa_verified: bool = False


@dataclass
class AuthenticatedAgent:
    agent_id: str
    organization_id: str
    credential_id: str
    scopes: list[str]


async def get_current_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token.",
        )
    token = authorization.removeprefix("Bearer ").strip()
    try:
        payload = decode_access_token(token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    purpose = str(payload.get("purpose", "access"))
    if purpose != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Challenge token cannot be used as an access token.",
        )

    user_id = str(payload.get("sub", ""))
    org_id = str(payload.get("org_id", ""))
    sid = payload.get("sid")
    stmt = (
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(User.id == user_id, Membership.organization_id == org_id, User.is_active.is_(True))
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User or organization membership not found.",
        )
    if sid:
        session = (
            await db.execute(
                select(UserSession).where(
                    UserSession.id == str(sid),
                    UserSession.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        exp_at = session.expires_at.replace(tzinfo=UTC) if session and session.expires_at.tzinfo is None else (session.expires_at if session else now)
        if session is None or session.revoked_at is not None or exp_at <= now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been revoked or expired.",
            )

    user, membership = row
    return CurrentUser(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=membership.organization_id,
        role=membership.role,
        session_id=str(sid) if sid else None,
        mfa_verified=bool(payload.get("mfa", False)),
    )


def require_roles(*allowed_roles: str):  # type: ignore[no-untyped-def]
    async def _checker(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not authorized for this operation.",
            )
        return current_user

    return _checker


async def authenticate_agent_or_user(
    authorization: str | None = Header(default=None),
    x_trace_agent_id: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> tuple[str, str | None]:
    """Authenticate either an Agent API credential (`trace_sk_...`) or a User JWT.

    Returns (organization_id, authenticated_agent_id_or_None).
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication header.",
        )
    token = authorization.removeprefix("Bearer ").strip()

    if token.startswith("trace_sk_"):
        secret_hash = hash_agent_credential(token)
        stmt = select(IntegrationCredential).where(
            IntegrationCredential.secret_hash == secret_hash,
            IntegrationCredential.revoked_at.is_(None),
        )
        cred = (await db.execute(stmt)).scalar_one_or_none()
        if cred is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked agent integration credential.",
            )
        if x_trace_agent_id and x_trace_agent_id != cred.agent_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agent ID header does not match credential.",
            )
        cred.last_used_at = datetime.now(UTC)
        await db.commit()
        return cred.organization_id, cred.agent_id

    # Otherwise validate JWT user token (for Console test/invocation workflows)
    try:
        payload = decode_access_token(token)
        if str(payload.get("purpose", "access")) != "access":
            raise ValueError("Challenge token rejected.")
        org_id = str(payload.get("org_id", ""))
        user_id = str(payload.get("sub", ""))
        sid = payload.get("sid")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    row = (
        await db.execute(
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(User.id == user_id, Membership.organization_id == org_id, User.is_active.is_(True))
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid membership.")
    if sid:
        session = (
            await db.execute(
                select(UserSession).where(
                    UserSession.id == str(sid),
                    UserSession.user_id == user_id,
                    UserSession.revoked_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if session is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked.")
    return org_id, None


async def verify_agent_in_org(
    db: AsyncSession, agent_id: str, organization_id: str
) -> Agent:
    agent = (
        await db.execute(
            select(Agent).where(Agent.id == agent_id, Agent.organization_id == organization_id)
        )
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found in organization.")
    return agent
