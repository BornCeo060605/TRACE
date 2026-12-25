"""Authentication and organization session endpoints."""

from __future__ import annotations

import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.security import (
    build_otpauth_uri,
    create_access_token,
    create_signed_ephemeral_token,
    decode_access_token,
    generate_refresh_token,
    generate_totp_secret,
    hash_password,
    hash_secret_token,
    verify_password,
    verify_totp_code,
)
from app.db import Membership, Organization, User, UserMFAConfig, UserSession, get_db
from app.dependencies import CurrentUser, get_current_user, require_roles
from app.services.gateway_service import append_db_audit_event
from app.services.session_service import issue_session_tokens, revoke_user_sessions
from app.services.vault_service import decrypt_vault_secret, encrypt_vault_secret
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/auth", tags=["auth"])

ALLOWED_ROLES = {"admin", "security_analyst", "approver", "developer", "viewer"}


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    organization_name: str = Field(min_length=2, max_length=160)


@router.post("/login")
async def login(payload: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    user = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password."
        )
    row = (
        await db.execute(
            select(Membership, Organization)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(Membership.user_id == user.id)
            .limit(1)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=403, detail="User has no organization membership.")
    mem, org = row

    mfa_cfg = (
        await db.execute(
            select(UserMFAConfig).where(
                UserMFAConfig.user_id == user.id, UserMFAConfig.enabled.is_(True)
            )
        )
    ).scalar_one_or_none()
    if mfa_cfg is not None:
        challenge = create_signed_ephemeral_token(
            {
                "sub": user.id,
                "email": user.email,
                "org_id": org.id,
                "role": mem.role,
                "auth_method": "password",
            },
            purpose="mfa_challenge",
            expires_minutes=5,
        )
        return {
            "mfa_required": True,
            "mfa_challenge_token": challenge,
            "mfa_methods": ["totp"],
        }

    bundle = await issue_session_tokens(
        db,
        user=user,
        organization=org,
        role=mem.role,
        auth_method="password",
        mfa_verified=False,
        http_request=request,
    )
    await db.commit()
    return bundle


@router.post("/register", status_code=201)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> dict:
    settings = get_settings()
    if not settings.allow_public_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public workspace registration is disabled. Contact an administrator.",
        )

    exists = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    normalized_name = " ".join(payload.organization_name.strip().split())
    slug = re.sub(r"[^a-z0-9-]+", "-", normalized_name.lower()).strip("-")[:100]
    if len(slug) < 2:
        raise HTTPException(status_code=422, detail="Invalid organization name.")
    org = (
        await db.execute(
            select(Organization).where(
                or_(
                    Organization.slug == slug,
                    func.lower(Organization.name) == normalized_name.lower(),
                )
            )
        )
    ).scalar_one_or_none()
    if org is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization with this name already exists. Request an invite from an administrator.",
        )
    org = Organization(name=normalized_name, slug=slug)
    db.add(org)
    await db.flush()

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.flush()
    mem = Membership(organization_id=org.id, user_id=user.id, role="admin")
    db.add(mem)
    await db.commit()

    token = create_access_token(
        user_id=user.id, email=user.email, organization_id=org.id, role="admin"
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "organization_id": org.id,
            "organization_name": org.name,
            "role": "admin",
        },
    }


@router.get("/me")
async def me(current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    org = (
        await db.execute(select(Organization).where(Organization.id == current_user.organization_id))
    ).scalar_one()
    mfa_cfg = (
        await db.execute(
            select(UserMFAConfig).where(
                UserMFAConfig.user_id == current_user.user_id,
                UserMFAConfig.enabled.is_(True),
            )
        )
    ).scalar_one_or_none()
    return {
        "id": current_user.user_id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "organization_id": current_user.organization_id,
        "organization_name": org.name,
        "role": current_user.role,
        "session_id": current_user.session_id,
        "mfa_verified": current_user.mfa_verified,
        "mfa_enabled": mfa_cfg is not None,
    }


class RefreshRequest(BaseModel):
    refresh_token: str
    session_id: str | None = None


class MFAVerifyPayload(BaseModel):
    code: str
    mfa_challenge_token: str | None = None


@router.post("/refresh")
async def refresh_session(payload: RefreshRequest, db: AsyncSession = Depends(get_db)) -> dict:
    rt_hash = hash_secret_token(payload.refresh_token.strip())
    session = (
        await db.execute(select(UserSession).where(UserSession.refresh_token_hash == rt_hash))
    ).scalar_one_or_none()
    if session is None:
        if payload.session_id:
            # Replay protection: revoke target session if an old rotated refresh token is reused
            target = (
                await db.execute(select(UserSession).where(UserSession.id == payload.session_id))
            ).scalar_one_or_none()
            if target is not None and target.revoked_at is None:
                target.revoked_at = datetime.now(UTC)
                target.revoked_reason = "refresh_token_replay_detected"
                await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or rotated refresh token.",
        )

    now = datetime.now(UTC)
    exp_at = session.expires_at.replace(tzinfo=UTC) if session.expires_at.tzinfo is None else session.expires_at
    if session.revoked_at is not None or exp_at <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is revoked or expired.",
        )

    row = (
        await db.execute(
            select(User, Membership, Organization)
            .join(Membership, Membership.user_id == User.id)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(
                User.id == session.user_id,
                Membership.organization_id == session.organization_id,
                User.is_active.is_(True),
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=401, detail="User is deactivated or removed.")
    user, mem, org = row

    settings = get_settings()
    new_refresh, new_hash = generate_refresh_token()
    session.refresh_token_hash = new_hash
    session.last_refreshed_at = now
    session.expires_at = now + timedelta(days=settings.refresh_token_expire_days)

    new_access = create_access_token(
        user_id=user.id,
        email=user.email,
        organization_id=org.id,
        role=mem.role,
        session_id=session.id,
        mfa_verified=session.mfa_verified,
        amr=[session.auth_method, "mfa"] if session.mfa_verified else [session.auth_method],
    )
    await db.commit()
    return {
        "access_token": new_access,
        "refresh_token": new_refresh,
        "token_type": "bearer",
        "expires_in": settings.jwt_expire_minutes * 60,
        "session_id": session.id,
        "mfa_verified": session.mfa_verified,
    }


@router.post("/logout")
async def logout(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if current_user.session_id:
        session = (
            await db.execute(
                select(UserSession).where(
                    UserSession.id == current_user.session_id,
                    UserSession.user_id == current_user.user_id,
                )
            )
        ).scalar_one_or_none()
        if session is not None and session.revoked_at is None:
            session.revoked_at = datetime.now(UTC)
            session.revoked_reason = "user_logout"
            await db.commit()
    return {"logged_out": True}


@router.get("/sessions")
async def list_sessions(
    all_org: bool = False,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = (
        select(UserSession, User.email)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.organization_id == current_user.organization_id)
    )
    if not (all_org and current_user.role in ("admin", "security_analyst")):
        stmt = stmt.where(UserSession.user_id == current_user.user_id)
    rows = (await db.execute(stmt.order_by(UserSession.created_at.desc()).limit(100))).all()
    return {
        "items": [
            {
                "id": s.id,
                "user_id": s.user_id,
                "email": email,
                "auth_method": s.auth_method,
                "sso_provider": s.sso_provider,
                "mfa_verified": s.mfa_verified,
                "is_current": s.id == current_user.session_id,
                "active": s.revoked_at is None,
                "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
                "revoked_reason": s.revoked_reason,
                "expires_at": s.expires_at.isoformat(),
                "created_at": s.created_at.isoformat(),
            }
            for s, email in rows
        ]
    }


@router.post("/sessions/{session_id}/revoke")
async def revoke_single_session(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    session = (
        await db.execute(
            select(UserSession).where(
                UserSession.id == session_id,
                UserSession.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if session.user_id != current_user.user_id and current_user.role not in ("admin", "security_analyst"):
        raise HTTPException(status_code=403, detail="Not authorized to revoke another user's session.")
    session.revoked_at = datetime.now(UTC)
    session.revoked_reason = f"revoked_by:{current_user.email}"
    await append_db_audit_event(
        db,
        organization_id=current_user.organization_id,
        agent_id="auth",
        session_id=session.id,
        task_id=session.user_id,
        event_type="USER_SESSION_REVOKED",
        decision="ALLOW",
        actor_id=current_user.user_id,
        payload={"target_session_id": session.id, "target_user_id": session.user_id},
    )
    await db.commit()
    return {"revoked": True, "session_id": session_id}


@router.post("/sessions/revoke-all")
async def revoke_all_sessions(
    user_id: str | None = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    target_uid = user_id or current_user.user_id
    if target_uid != current_user.user_id and current_user.role not in ("admin", "security_analyst"):
        raise HTTPException(status_code=403, detail="Not authorized to revoke sessions for another user.")
    count = await revoke_user_sessions(
        db,
        user_id=target_uid,
        organization_id=current_user.organization_id,
        reason=f"revoke_all_by:{current_user.email}",
    )
    await db.commit()
    return {"revoked_count": count, "user_id": target_uid}


@router.post("/mfa/enroll")
async def mfa_enroll(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    secret = generate_totp_secret()
    encrypted = encrypt_vault_secret(current_user.organization_id, secret)
    recovery_plain = [secrets.token_hex(4).upper() for _ in range(4)]
    recovery_hashes = [hash_secret_token(rc) for rc in recovery_plain]

    cfg = (
        await db.execute(select(UserMFAConfig).where(UserMFAConfig.user_id == current_user.user_id))
    ).scalar_one_or_none()
    if cfg is None:
        cfg = UserMFAConfig(
            organization_id=current_user.organization_id,
            user_id=current_user.user_id,
            totp_secret_encrypted=encrypted,
            enabled=False,
            recovery_codes_hashes=recovery_hashes,
        )
        db.add(cfg)
    else:
        cfg.totp_secret_encrypted = encrypted
        cfg.enabled = False
        cfg.recovery_codes_hashes = recovery_hashes
    await db.commit()
    return {
        "secret": secret,
        "otpauth_uri": build_otpauth_uri(email=current_user.email, secret=secret),
        "recovery_codes": recovery_plain,
    }


@router.post("/mfa/verify")
async def mfa_verify(
    payload: MFAVerifyPayload,
    request: Request,
    authorization: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Mode A: Step-up challenge exchange after /login or /sso returned mfa_required=true
    if payload.mfa_challenge_token:
        try:
            claims = decode_access_token(payload.mfa_challenge_token)
            if claims.get("purpose") != "mfa_challenge":
                raise ValueError("Invalid challenge token.")
        except Exception as exc:
            raise HTTPException(status_code=401, detail="Invalid or expired MFA challenge token.") from exc

        uid = str(claims["sub"])
        org_id = str(claims["org_id"])
        row = (
            await db.execute(
                select(User, Membership, Organization, UserMFAConfig)
                .join(Membership, Membership.user_id == User.id)
                .join(Organization, Organization.id == Membership.organization_id)
                .join(UserMFAConfig, UserMFAConfig.user_id == User.id)
                .where(User.id == uid, Membership.organization_id == org_id, User.is_active.is_(True))
            )
        ).first()
        if row is None:
            raise HTTPException(status_code=401, detail="MFA configuration not found.")
        user, mem, org, mfa_cfg = row
        secret = decrypt_vault_secret(org.id, mfa_cfg.totp_secret_encrypted)
        ok = verify_totp_code(secret, payload.code)
        if not ok:
            rc_hash = hash_secret_token(payload.code.strip().upper())
            if any(hmac.compare_digest(rc_hash, h) for h in mfa_cfg.recovery_codes_hashes):
                ok = True
                mfa_cfg.recovery_codes_hashes = [h for h in mfa_cfg.recovery_codes_hashes if not hmac.compare_digest(rc_hash, h)]
        if not ok:
            raise HTTPException(status_code=401, detail="Invalid TOTP or recovery code.")

        bundle = await issue_session_tokens(
            db,
            user=user,
            organization=org,
            role=mem.role,
            auth_method=str(claims.get("auth_method", "password")),
            sso_provider=claims.get("sso_provider"),
            mfa_verified=True,
            amr=[str(claims.get("auth_method", "password")), "otp", "mfa"],
            http_request=request,
        )
        await db.commit()
        return bundle

    # Mode B: Activate pending MFA enrollment for an authenticated user
    auth_hdr = request.headers.get("authorization") or authorization
    if not auth_hdr or not auth_hdr.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required to verify MFA enrollment.")
    access_claims = decode_access_token(auth_hdr.removeprefix("Bearer ").strip())
    uid = str(access_claims.get("sub", ""))
    org_id = str(access_claims.get("org_id", ""))
    mfa_cfg = (
        await db.execute(select(UserMFAConfig).where(UserMFAConfig.user_id == uid))
    ).scalar_one_or_none()
    if mfa_cfg is None or not mfa_cfg.totp_secret_encrypted:
        raise HTTPException(status_code=400, detail="Enroll TOTP MFA first.")
    secret = decrypt_vault_secret(org_id, mfa_cfg.totp_secret_encrypted)
    if not verify_totp_code(secret, payload.code):
        raise HTTPException(status_code=401, detail="Invalid 6-digit authenticator code.")
    mfa_cfg.enabled = True
    mfa_cfg.verified_at = datetime.now(UTC)
    await db.commit()
    return {"mfa_enabled": True}


@router.post("/mfa/disable")
async def mfa_disable(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    mfa_cfg = (
        await db.execute(
            select(UserMFAConfig).where(UserMFAConfig.user_id == current_user.user_id)
        )
    ).scalar_one_or_none()
    if mfa_cfg is not None:
        mfa_cfg.enabled = False
        await db.commit()
    return {"mfa_enabled": False}


class UserProvisionRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=10, max_length=128)
    role: str = Field(default="developer")


class UserRoleUpdateRequest(BaseModel):
    role: str


@router.get("/users")
async def list_org_users(
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.organization_id == current_user.organization_id)
            .order_by(Membership.created_at.asc())
        )
    ).all()
    return {
        "items": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": m.role,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat(),
            }
            for u, m in rows
        ]
    }


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_org_user(
    payload: UserProvisionRequest,
    current_user: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    role = payload.role.strip().lower()
    if role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role '{role}'. Allowed roles: {sorted(ALLOWED_ROLES)}.",
        )
    existing = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User email already exists.")
    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.flush()
    membership = Membership(
        organization_id=current_user.organization_id,
        user_id=user.id,
        role=role,
    )
    db.add(membership)
    await db.commit()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": role,
        "is_active": user.is_active,
    }


@router.patch("/users/{user_id}/role")
async def update_org_user_role(
    user_id: str,
    payload: UserRoleUpdateRequest,
    current_user: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    role = payload.role.strip().lower()
    if role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role '{role}'. Allowed roles: {sorted(ALLOWED_ROLES)}.",
        )
    membership = (
        await db.execute(
            select(Membership).where(
                Membership.organization_id == current_user.organization_id,
                Membership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(status_code=404, detail="User membership not found.")
    if user_id == current_user.user_id and role != "admin":
        admin_count = (
            await db.execute(
                select(func.count(Membership.id)).where(
                    Membership.organization_id == current_user.organization_id,
                    Membership.role == "admin",
                )
            )
        ).scalar_one()
        if admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot demote the sole organization administrator.",
            )
    membership.role = role
    await db.commit()
    return {"user_id": user_id, "role": role}
