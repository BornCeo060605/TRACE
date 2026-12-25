"""Session lifecycle, refresh token rotation, immediate revocation & federated user provisioning."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
)
from app.db import ExternalIdentity, Membership, Organization, User, UserSession
from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def issue_session_tokens(
    db: AsyncSession,
    *,
    user: User,
    organization: Organization,
    role: str,
    auth_method: str,
    sso_provider: str | None = None,
    mfa_verified: bool = False,
    amr: list[str] | None = None,
    http_request: Request | None = None,
) -> dict[str, Any]:
    """Create a revocable DB UserSession and issue short-lived access + rotating refresh tokens."""
    settings = get_settings()
    raw_refresh, refresh_hash = generate_refresh_token()
    now = datetime.now(UTC)
    ua = (http_request.headers.get("user-agent", "")[:290] if http_request else "")
    ip = (http_request.client.host if http_request and http_request.client else "")

    session = UserSession(
        organization_id=organization.id,
        user_id=user.id,
        refresh_token_hash=refresh_hash,
        auth_method=auth_method,
        sso_provider=sso_provider,
        mfa_verified=mfa_verified,
        user_agent=ua,
        ip_address=ip,
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        last_refreshed_at=now,
    )
    db.add(session)
    await db.flush()

    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        organization_id=organization.id,
        role=role,
        session_id=session.id,
        mfa_verified=mfa_verified,
        amr=amr or ([auth_method, "mfa"] if mfa_verified else [auth_method]),
    )
    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.jwt_expire_minutes * 60,
        "session_id": session.id,
        "mfa_verified": mfa_verified,
        "auth_method": auth_method,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "organization_id": organization.id,
            "organization_name": organization.name,
            "role": role,
        },
    }


async def revoke_user_sessions(
    db: AsyncSession,
    *,
    user_id: str,
    reason: str,
    organization_id: str | None = None,
) -> int:
    """Immediately revoke all active sessions for a user (used by logout-all and SCIM)."""
    stmt = select(UserSession).where(
        UserSession.user_id == user_id,
        UserSession.revoked_at.is_(None),
    )
    if organization_id:
        stmt = stmt.where(UserSession.organization_id == organization_id)
    sessions = list((await db.execute(stmt)).scalars().all())
    now = datetime.now(UTC)
    for sess in sessions:
        sess.revoked_at = now
        sess.revoked_reason = reason
    return len(sessions)


async def upsert_federated_user(
    db: AsyncSession,
    *,
    organization_id: str,
    email: str,
    full_name: str,
    provider: str,
    external_id: str,
    default_role: str = "developer",
    auto_provision: bool = True,
    groups: list[str] | None = None,
) -> tuple[User, Membership, Organization]:
    """Resolve or JIT-provision an enterprise SSO user cleanly inside the tenant."""
    org = (
        await db.execute(select(Organization).where(Organization.id == organization_id))
    ).scalar_one()

    norm_email = email.strip().lower()
    user = (await db.execute(select(User).where(User.email == norm_email))).scalar_one_or_none()
    if user is None:
        if not auto_provision:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="JIT provisioning is disabled for this SSO connection; provision via SCIM first.",
            )
        import secrets

        user = User(
            email=norm_email,
            full_name=full_name.strip() or norm_email.split("@")[0],
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
        )
        db.add(user)
        await db.flush()
    elif not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated or deprovisioned via SCIM.",
        )

    mem = (
        await db.execute(
            select(Membership).where(
                Membership.organization_id == organization_id,
                Membership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        if not auto_provision:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User is not a member of this organization.",
            )
        mem = Membership(
            organization_id=organization_id,
            user_id=user.id,
            role=default_role,
        )
        db.add(mem)
        await db.flush()

    ext = (
        await db.execute(
            select(ExternalIdentity).where(
                ExternalIdentity.organization_id == organization_id,
                ExternalIdentity.provider == provider,
                ExternalIdentity.external_id == external_id,
            )
        )
    ).scalar_one_or_none()
    if ext is None:
        ext = ExternalIdentity(
            organization_id=organization_id,
            user_id=user.id,
            provider=provider,
            external_id=external_id,
            groups_json=groups or [],
        )
        db.add(ext)
    else:
        ext.groups_json = groups or ext.groups_json

    return user, mem, org
