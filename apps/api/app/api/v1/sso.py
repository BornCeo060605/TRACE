"""Enterprise SSO (Okta, Microsoft Entra ID, Google Workspace OIDC + SAML 2.0) & SCIM Token routes."""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.security import create_signed_ephemeral_token, generate_scim_token
from app.db import Organization, SCIMToken, SSOConnection, UserMFAConfig, get_db
from app.dependencies import CurrentUser, require_roles
from app.services.gateway_service import append_db_audit_event
from app.services.session_service import issue_session_tokens, upsert_federated_user
from app.services.sso_service import (
    PROVIDER_TEMPLATES,
    build_oidc_authorize_url,
    build_saml_sp_metadata,
    exchange_and_verify_oidc,
    verify_saml_response,
)
from app.services.vault_service import encrypt_vault_secret
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/auth", tags=["sso-scim"])


class SSOConnectionCreateRequest(BaseModel):
    provider: str = Field(pattern="^(okta|entra_id|google_workspace|custom_oidc|custom_saml)$")
    protocol: str = Field(pattern="^(oidc|saml2)$")
    display_name: str = Field(min_length=2, max_length=160)
    enabled: bool = True
    require_mfa: bool = True
    auto_provision: bool = True
    default_role: str = "developer"
    issuer: str = ""
    client_id: str = ""
    client_secret: str = ""
    authorization_endpoint: str = ""
    token_endpoint: str = ""
    jwks_uri: str = ""
    allowed_domains: list[str] = Field(default_factory=list)
    idp_entity_id: str = ""
    idp_sso_url: str = ""
    idp_x509_cert_pem: str = ""
    sp_entity_id: str = ""


class OIDCCallbackPayload(BaseModel):
    code: str
    state: str


class SCIMTokenCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


@router.get("/sso/providers")
async def list_public_sso_providers(
    org_slug: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Public endpoint for Login UI showing enabled Enterprise SSO connections (never exposes secrets)."""
    stmt = (
        select(SSOConnection, Organization)
        .join(Organization, Organization.id == SSOConnection.organization_id)
        .where(SSOConnection.enabled.is_(True))
    )
    if org_slug:
        stmt = stmt.where(Organization.slug == org_slug)
    rows = (await db.execute(stmt)).all()
    return {
        "templates": PROVIDER_TEMPLATES,
        "connections": [
            {
                "id": conn.id,
                "provider": conn.provider,
                "protocol": conn.protocol,
                "display_name": conn.display_name,
                "organization_name": org.name,
                "organization_slug": org.slug,
                "require_mfa": conn.require_mfa,
            }
            for conn, org in rows
        ],
    }


@router.get("/sso/connections")
async def list_sso_connections(
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conns = (
        await db.execute(
            select(SSOConnection)
            .where(SSOConnection.organization_id == current_user.organization_id)
            .order_by(SSOConnection.created_at.desc())
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": c.id,
                "provider": c.provider,
                "protocol": c.protocol,
                "display_name": c.display_name,
                "enabled": c.enabled,
                "require_mfa": c.require_mfa,
                "auto_provision": c.auto_provision,
                "default_role": c.default_role,
                "issuer": c.issuer,
                "client_id": c.client_id,
                "has_client_secret": bool(c.client_secret_encrypted),
                "authorization_endpoint": c.authorization_endpoint,
                "token_endpoint": c.token_endpoint,
                "jwks_uri": c.jwks_uri,
                "allowed_domains": c.allowed_domains,
                "idp_entity_id": c.idp_entity_id,
                "idp_sso_url": c.idp_sso_url,
                "has_x509_cert": bool(c.idp_x509_cert_pem),
                "sp_entity_id": c.sp_entity_id,
            }
            for c in conns
        ]
    }


@router.post("/sso/connections", status_code=status.HTTP_201_CREATED)
async def create_sso_connection(
    payload: SSOConnectionCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    encrypted_secret = (
        encrypt_vault_secret(current_user.organization_id, payload.client_secret)
        if payload.client_secret
        else ""
    )
    conn = SSOConnection(
        organization_id=current_user.organization_id,
        provider=payload.provider,
        protocol=payload.protocol,
        display_name=payload.display_name,
        enabled=payload.enabled,
        require_mfa=payload.require_mfa,
        auto_provision=payload.auto_provision,
        default_role=payload.default_role,
        issuer=payload.issuer,
        client_id=payload.client_id,
        client_secret_encrypted=encrypted_secret,
        authorization_endpoint=payload.authorization_endpoint,
        token_endpoint=payload.token_endpoint,
        jwks_uri=payload.jwks_uri,
        allowed_domains=payload.allowed_domains,
        idp_entity_id=payload.idp_entity_id,
        idp_sso_url=payload.idp_sso_url,
        idp_x509_cert_pem=payload.idp_x509_cert_pem,
        sp_entity_id=payload.sp_entity_id,
    )
    db.add(conn)
    await db.flush()
    await append_db_audit_event(
        db,
        organization_id=current_user.organization_id,
        agent_id="sso",
        session_id="admin-sso",
        task_id=conn.id,
        event_type="SSO_CONNECTION_CREATED",
        decision="ALLOW",
        actor_id=current_user.user_id,
        payload={"provider": conn.provider, "protocol": conn.protocol, "require_mfa": conn.require_mfa},
    )
    await db.commit()
    return {
        "id": conn.id,
        "provider": conn.provider,
        "protocol": conn.protocol,
        "display_name": conn.display_name,
        "require_mfa": conn.require_mfa,
    }


@router.delete("/sso/connections/{connection_id}")
async def delete_sso_connection(
    connection_id: str,
    current_user: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = (
        await db.execute(
            select(SSOConnection).where(
                SSOConnection.id == connection_id,
                SSOConnection.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(status_code=404, detail="SSO connection not found.")
    await db.delete(conn)
    await db.commit()
    return {"deleted": True, "id": connection_id}


@router.get("/sso/oidc/{connection_id}/authorize")
async def oidc_authorize(
    connection_id: str,
    request: Request,
    redirect_uri: str | None = Query(default=None),
    redirect: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
):
    conn = (
        await db.execute(
            select(SSOConnection).where(SSOConnection.id == connection_id, SSOConnection.enabled.is_(True))
        )
    ).scalar_one_or_none()
    if conn is None or conn.protocol != "oidc":
        raise HTTPException(status_code=404, detail="Enabled OIDC connection not found.")
    base_url = str(request.base_url).rstrip("/")
    cb_uri = redirect_uri or f"{base_url}/?sso_connection={conn.id}"
    auth_info = build_oidc_authorize_url(conn, redirect_uri=cb_uri)
    if redirect:
        return RedirectResponse(url=auth_info["authorization_url"])
    return auth_info


async def _complete_federated_login(
    db: AsyncSession,
    conn: SSOConnection,
    identity: dict,
    *,
    auth_method: str,
    http_request: Request,
) -> dict:
    user, mem, org = await upsert_federated_user(
        db,
        organization_id=conn.organization_id,
        email=identity["email"],
        full_name=identity["full_name"],
        provider=conn.provider,
        external_id=identity["subject"],
        default_role=conn.default_role,
        auto_provision=conn.auto_provision,
        groups=identity.get("groups", []),
    )

    mfa_verified = bool(identity.get("mfa_verified", False))
    if conn.require_mfa and not mfa_verified:
        user_mfa = (
            await db.execute(
                select(UserMFAConfig).where(UserMFAConfig.user_id == user.id, UserMFAConfig.enabled.is_(True))
            )
        ).scalar_one_or_none()
        if user_mfa is not None:
            challenge = create_signed_ephemeral_token(
                {
                    "sub": user.id,
                    "email": user.email,
                    "org_id": org.id,
                    "role": mem.role,
                    "auth_method": auth_method,
                    "sso_provider": conn.provider,
                },
                purpose="mfa_challenge",
                expires_minutes=5,
            )
            await db.commit()
            return {"mfa_required": True, "mfa_challenge_token": challenge, "mfa_methods": ["totp"]}

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="MFA enforcement failed: IdP assertion did not confirm multi-factor authentication (amr).",
        )

    session_bundle = await issue_session_tokens(
        db,
        user=user,
        organization=org,
        role=mem.role,
        auth_method=auth_method,
        sso_provider=conn.provider,
        mfa_verified=mfa_verified,
        amr=identity.get("amr"),
        http_request=http_request,
    )
    await append_db_audit_event(
        db,
        organization_id=org.id,
        agent_id="sso",
        session_id=session_bundle["session_id"],
        task_id=user.id,
        event_type="SSO_LOGIN_SUCCEEDED",
        decision="ALLOW",
        actor_id=user.id,
        payload={"provider": conn.provider, "auth_method": auth_method, "mfa_verified": mfa_verified},
    )
    await db.commit()
    return session_bundle


@router.post("/sso/oidc/{connection_id}/callback")
async def oidc_callback(
    connection_id: str,
    payload: OIDCCallbackPayload,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = (
        await db.execute(
            select(SSOConnection).where(SSOConnection.id == connection_id, SSOConnection.enabled.is_(True))
        )
    ).scalar_one_or_none()
    if conn is None or conn.protocol != "oidc":
        raise HTTPException(status_code=404, detail="Enabled OIDC connection not found.")
    identity = await exchange_and_verify_oidc(conn, code=payload.code, state=payload.state)
    return await _complete_federated_login(db, conn, identity, auth_method="oidc", http_request=request)


@router.get("/sso/saml/{connection_id}/metadata")
async def saml_sp_metadata(
    connection_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    conn = (
        await db.execute(select(SSOConnection).where(SSOConnection.id == connection_id))
    ).scalar_one_or_none()
    if conn is None or conn.protocol != "saml2":
        raise HTTPException(status_code=404, detail="SAML 2.0 connection not found.")
    settings = get_settings()
    base = settings.public_base_url or str(request.base_url).rstrip("/")
    xml_doc = build_saml_sp_metadata(conn, base_url=base)
    return Response(content=xml_doc, media_type="application/samlmetadata+xml")


@router.post("/sso/saml/{connection_id}/acs")
async def saml_acs(
    connection_id: str,
    request: Request,
    SAMLResponse: str = Form(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    conn = (
        await db.execute(
            select(SSOConnection).where(SSOConnection.id == connection_id, SSOConnection.enabled.is_(True))
        )
    ).scalar_one_or_none()
    if conn is None or conn.protocol != "saml2":
        raise HTTPException(status_code=404, detail="Enabled SAML 2.0 connection not found.")
    identity = verify_saml_response(conn, SAMLResponse)
    return await _complete_federated_login(db, conn, identity, auth_method="saml2", http_request=request)


# --- Admin SCIM 2.0 Token Management ---
@router.get("/scim/tokens")
async def list_scim_tokens(
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tokens = (
        await db.execute(
            select(SCIMToken)
            .where(SCIMToken.organization_id == current_user.organization_id)
            .order_by(SCIMToken.created_at.desc())
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": t.id,
                "name": t.name,
                "token_prefix": t.token_prefix,
                "last_used_at": t.last_used_at.isoformat() if t.last_used_at else None,
                "revoked_at": t.revoked_at.isoformat() if t.revoked_at else None,
                "created_at": t.created_at.isoformat(),
            }
            for t in tokens
        ]
    }


@router.post("/scim/tokens", status_code=status.HTTP_201_CREATED)
async def create_scim_token(
    payload: SCIMTokenCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    raw, prefix, hashed = generate_scim_token()
    row = SCIMToken(
        organization_id=current_user.organization_id,
        name=payload.name,
        token_prefix=prefix,
        token_hash=hashed,
        created_by_user_id=current_user.user_id,
    )
    db.add(row)
    await db.flush()
    await append_db_audit_event(
        db,
        organization_id=current_user.organization_id,
        agent_id="scim",
        session_id="admin-scim",
        task_id=row.id,
        event_type="SCIM_TOKEN_CREATED",
        decision="ALLOW",
        actor_id=current_user.user_id,
        payload={"name": payload.name, "token_prefix": prefix},
    )
    await db.commit()
    return {"id": row.id, "name": row.name, "token_prefix": prefix, "token": raw}


@router.delete("/scim/tokens/{token_id}")
async def revoke_scim_token(
    token_id: str,
    current_user: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (
        await db.execute(
            select(SCIMToken).where(
                SCIMToken.id == token_id,
                SCIMToken.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM token not found.")
    row.revoked_at = datetime.now(UTC)
    await db.commit()
    return {"revoked": True, "id": token_id}
