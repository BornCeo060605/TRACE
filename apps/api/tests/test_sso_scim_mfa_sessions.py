"""Tests for Enterprise SSO (OIDC / SAML 2.0), MFA TOTP, SCIM 2.0 deprovisioning, and Session Revocation."""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_identity.db"
    test_admin_pw = secrets.token_urlsafe(24)
    monkeypatch.setenv("TRACE_DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("TRACE_DATABASE_SYNC_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("TRACE_ADMIN_PASSWORD", test_admin_pw)
    monkeypatch.setenv("TRACE_ALLOW_PUBLIC_REGISTRATION", "false")
    monkeypatch.setenv("TRACE_JWT_EXPIRE_MINUTES", "15")

    from app.core.config import get_settings
    from app.db import Base, get_engine, get_session_factory, reset_db_engine
    from app.main import create_app
    from app.services.seed_service import ensure_seed_data

    get_settings.cache_clear()
    reset_db_engine()

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with get_session_factory()() as db:
        await ensure_seed_data(db)

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver/api/v1") as client:
        yield client

    await engine.dispose()
    reset_db_engine()


async def _login_admin(client: AsyncClient) -> tuple[dict[str, str], dict]:
    resp = await client.post(
        "/auth/login",
        json={"email": "admin@trace.sec", "password": os.environ["TRACE_ADMIN_PASSWORD"]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body


def _generate_rsa_cert_and_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "idp.acme.test")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("utf-8")
    return key, cert_pem


def _build_signed_saml_b64(
    private_key: rsa.RSAPrivateKey,
    *,
    idp_entity: str,
    sp_entity: str,
    email: str,
    authn_context: str,
    tamper_email_after_sign: str | None = None,
) -> str:
    future = (datetime.now(UTC) + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    subject_xml = (
        f'<saml:Subject xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion">'
        f"<saml:NameID>{email}</saml:NameID></saml:Subject>"
    )
    conditions_xml = (
        f'<saml:Conditions xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" NotOnOrAfter="{future}">'
        f"<saml:AudienceRestriction><saml:Audience>{sp_entity}</saml:Audience></saml:AudienceRestriction>"
        f"</saml:Conditions>"
    )
    bound_bytes = (
        ET.canonicalize(subject_xml) + ET.canonicalize(conditions_xml)
    ).encode("utf-8")
    digest_b64 = base64.b64encode(hashlib.sha256(bound_bytes).digest()).decode("ascii")

    signed_info_xml = (
        '<ds:SignedInfo xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
        '<ds:Reference URI="#assertion-1">'
        f"<ds:DigestValue>{digest_b64}</ds:DigestValue>"
        "</ds:Reference>"
        "</ds:SignedInfo>"
    )
    canon_signed_info = ET.canonicalize(signed_info_xml).encode("utf-8")
    sig_bytes = private_key.sign(canon_signed_info, padding.PKCS1v15(), hashes.SHA256())
    sig_b64 = base64.b64encode(sig_bytes).decode("ascii")

    final_subject = (
        subject_xml.replace(email, tamper_email_after_sign)
        if tamper_email_after_sign
        else subject_xml
    )
    saml_xml = (
        '<samlp:Response xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" '
        'xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" '
        'xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
        '<saml:Assertion ID="assertion-1">'
        f"<saml:Issuer>{idp_entity}</saml:Issuer>"
        f"<ds:Signature>{signed_info_xml}<ds:SignatureValue>{sig_b64}</ds:SignatureValue></ds:Signature>"
        f"{final_subject}"
        f"{conditions_xml}"
        "<saml:AuthnStatement>"
        f"<saml:AuthnContext><saml:AuthnContextClassRef>{authn_context}</saml:AuthnContextClassRef></saml:AuthnContext>"
        "</saml:AuthnStatement>"
        "<saml:AttributeStatement>"
        f'<saml:Attribute Name="email"><saml:AttributeValue>{tamper_email_after_sign or email}</saml:AttributeValue></saml:Attribute>'
        '<saml:Attribute Name="displayName"><saml:AttributeValue>Federated User</saml:AttributeValue></saml:Attribute>'
        "</saml:AttributeStatement>"
        "</saml:Assertion>"
        "</samlp:Response>"
    )
    return base64.b64encode(saml_xml.encode("utf-8")).decode("ascii")


@pytest.mark.asyncio
async def test_mfa_enrollment_stepup_refresh_rotation_and_session_revocation(
    api_client: AsyncClient,
) -> None:
    from app.core.security import decode_access_token, generate_totp_code

    admin_headers, login_bundle = await _login_admin(api_client)
    # 1. Verify short-lived access token (~15 min = 900s) + refresh token issued
    claims = decode_access_token(login_bundle["access_token"])
    assert claims["exp"] - claims["iat"] == 900
    assert login_bundle["refresh_token"].startswith("trace_rt_")
    session_id = login_bundle["session_id"]

    # 2. Enroll TOTP MFA and verify activation
    enroll_resp = await api_client.post("/auth/mfa/enroll", headers=admin_headers)
    assert enroll_resp.status_code == 200
    totp_secret = enroll_resp.json()["secret"]
    valid_code = generate_totp_code(totp_secret)

    act_resp = await api_client.post(
        "/auth/mfa/verify",
        headers=admin_headers,
        json={"code": valid_code},
    )
    assert act_resp.status_code == 200
    assert act_resp.json()["mfa_enabled"] is True

    # 3. Password login now requires MFA challenge; challenge token cannot be used as Bearer
    chal_login = await api_client.post(
        "/auth/login",
        json={"email": "admin@trace.sec", "password": os.environ["TRACE_ADMIN_PASSWORD"]},
    )
    assert chal_login.status_code == 200
    chal_body = chal_login.json()
    assert chal_body["mfa_required"] is True
    challenge_token = chal_body["mfa_challenge_token"]

    blocked_me = await api_client.get(
        "/auth/me", headers={"Authorization": f"Bearer {challenge_token}"}
    )
    assert blocked_me.status_code == 401

    # 4. Complete MFA challenge with 6-digit TOTP -> receives mfa_verified session + tokens
    verified_login = await api_client.post(
        "/auth/mfa/verify",
        json={"code": generate_totp_code(totp_secret), "mfa_challenge_token": challenge_token},
    )
    assert verified_login.status_code == 200
    mfa_bundle = verified_login.json()
    assert mfa_bundle["mfa_verified"] is True
    rt1 = mfa_bundle["refresh_token"]
    mfa_sid = mfa_bundle["session_id"]

    # 5. Rotate refresh token cleanly, then confirm replay of old refresh token revokes session
    rot_resp = await api_client.post(
        "/auth/refresh", json={"refresh_token": rt1, "session_id": mfa_sid}
    )
    assert rot_resp.status_code == 200
    new_access = rot_resp.json()["access_token"]
    assert rot_resp.json()["refresh_token"] != rt1

    replay_resp = await api_client.post(
        "/auth/refresh", json={"refresh_token": rt1, "session_id": mfa_sid}
    )
    assert replay_resp.status_code == 401

    # Session killed by replay detection rejects even the fresh access token immediately!
    revoked_me = await api_client.get("/auth/me", headers={"Authorization": f"Bearer {new_access}"})
    assert revoked_me.status_code == 401

    # Revoke first session explicitly
    rev_explicit = await api_client.post(f"/auth/sessions/{session_id}/revoke", headers=admin_headers)
    assert rev_explicit.status_code == 200
    me_after_revoke = await api_client.get("/auth/me", headers=admin_headers)
    assert me_after_revoke.status_code == 401


@pytest.mark.asyncio
async def test_oidc_okta_entra_google_and_saml_mfa_verification(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import sso_service

    admin_headers, _ = await _login_admin(api_client)
    priv_key, cert_pem = _generate_rsa_cert_and_key()

    # 1. Configure Okta OIDC connection with MFA required
    okta_resp = await api_client.post(
        "/auth/sso/connections",
        headers=admin_headers,
        json={
            "provider": "okta",
            "protocol": "oidc",
            "display_name": "Okta Corp",
            "require_mfa": True,
            "auto_provision": True,
            "default_role": "security_analyst",
            "issuer": "https://acme.okta.com/oauth2/default",
            "client_id": "okta-client-123",
            "client_secret": "okta-super-secret",
            "authorization_endpoint": "https://acme.okta.com/oauth2/default/v1/authorize",
            "token_endpoint": "https://acme.okta.com/oauth2/default/v1/token",
            "jwks_uri": "https://acme.okta.com/oauth2/default/v1/keys",
            "allowed_domains": ["acme.io"],
        },
    )
    assert okta_resp.status_code == 201, okta_resp.text
    okta_id = okta_resp.json()["id"]

    # Public discovery lists enabled providers cleanly without secrets
    pub = await api_client.get("/auth/sso/providers")
    assert pub.status_code == 200
    assert any(c["id"] == okta_id for c in pub.json()["connections"])
    assert "okta-super-secret" not in pub.text

    auth_res = await api_client.get(
        f"/auth/sso/oidc/{okta_id}/authorize",
        params={"redirect_uri": "http://localhost:8000/cb"},
    )
    assert auth_res.status_code == 200
    state_tok = auth_res.json()["state"]
    from app.core.security import decode_access_token

    nonce = decode_access_token(state_tok)["nonce"]

    # Build real RS256 JWKS + signed ID token from RSA private key
    jwk_dict = jwt.PyJWK(
        jwt.algorithms.RSAAlgorithm.to_jwk(priv_key.public_key(), as_dict=True)
    )._jwk_data
    jwk_dict["kid"] = "okta-key-1"

    def make_id_token(email: str, amr: list[str]) -> str:
        now = datetime.now(UTC)
        return jwt.encode(
            {
                "iss": "https://acme.okta.com/oauth2/default",
                "aud": "okta-client-123",
                "sub": "okta|u-900",
                "email": email,
                "name": "Okta Analyst",
                "nonce": nonce,
                "amr": amr,
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(minutes=10)).timestamp()),
            },
            priv_key,
            algorithm="RS256",
            headers={"kid": "okta-key-1"},
        )

    # Mock OIDC HTTP exchange with fail-closed test: first missing MFA -> 403, then MFA -> 200
    current_id_token = {"tok": make_id_token("jane@acme.io", ["pwd"])}

    def oidc_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"id_token": current_id_token["tok"]})
        if request.url.path.endswith("/keys"):
            return httpx.Response(200, json={"keys": [jwk_dict]})
        return httpx.Response(404)

    orig_exchange = sso_service.exchange_and_verify_oidc

    async def patched_exchange(conn, *, code, state):
        return await orig_exchange(
            conn, code=code, state=state, transport=httpx.MockTransport(oidc_handler)
        )

    monkeypatch.setattr("app.api.v1.sso.exchange_and_verify_oidc", patched_exchange)

    # Without MFA claim, Okta SSO fails closed (403)
    no_mfa_cb = await api_client.post(
        f"/auth/sso/oidc/{okta_id}/callback",
        json={"code": "auth-code-1", "state": state_tok},
    )
    assert no_mfa_cb.status_code == 403

    # With MFA amr claim -> JIT provisions analyst & creates MFA-verified session!
    current_id_token["tok"] = make_id_token("jane@acme.io", ["pwd", "mfa"])
    ok_cb = await api_client.post(
        f"/auth/sso/oidc/{okta_id}/callback",
        json={"code": "auth-code-2", "state": state_tok},
    )
    assert ok_cb.status_code == 200
    assert ok_cb.json()["mfa_verified"] is True
    assert ok_cb.json()["user"]["role"] == "security_analyst"

    # 2. Configure SAML 2.0 (Entra ID / Enterprise SAML) & verify XML X.509 signature + tamper fail-closed
    saml_resp = await api_client.post(
        "/auth/sso/connections",
        headers=admin_headers,
        json={
            "provider": "entra_id",
            "protocol": "saml2",
            "display_name": "Entra SAML",
            "require_mfa": True,
            "auto_provision": True,
            "default_role": "approver",
            "idp_entity_id": "https://sts.windows.net/tenant-1/",
            "idp_sso_url": "https://login.microsoftonline.com/tenant-1/saml2",
            "idp_x509_cert_pem": cert_pem,
            "sp_entity_id": "https://trace.acme.io/sp",
            "allowed_domains": ["acme.io"],
        },
    )
    assert saml_resp.status_code == 201
    saml_id = saml_resp.json()["id"]

    meta = await api_client.get(f"/auth/sso/saml/{saml_id}/metadata")
    assert meta.status_code == 200
    assert "SPSSODescriptor" in meta.text

    # Tampered SAML Subject fails digest check (401)
    tampered_b64 = _build_signed_saml_b64(
        priv_key,
        idp_entity="https://sts.windows.net/tenant-1/",
        sp_entity="https://trace.acme.io/sp",
        email="bob@acme.io",
        authn_context="http://schemas.microsoft.com/claims/multipleauthn",
        tamper_email_after_sign="attacker@acme.io",
    )
    tamper_acs = await api_client.post(
        f"/auth/sso/saml/{saml_id}/acs",
        data={"SAMLResponse": tampered_b64},
    )
    assert tamper_acs.status_code == 401

    # Authentic signed SAML assertion with Entra multipleauthn MFA succeeds
    valid_saml_b64 = _build_signed_saml_b64(
        priv_key,
        idp_entity="https://sts.windows.net/tenant-1/",
        sp_entity="https://trace.acme.io/sp",
        email="bob@acme.io",
        authn_context="http://schemas.microsoft.com/claims/multipleauthn",
    )
    ok_acs = await api_client.post(
        f"/auth/sso/saml/{saml_id}/acs",
        data={"SAMLResponse": valid_saml_b64},
    )
    assert ok_acs.status_code == 200
    assert ok_acs.json()["mfa_verified"] is True
    assert ok_acs.json()["user"]["role"] == "approver"


@pytest.mark.asyncio
async def test_scim_user_provisioning_and_immediate_deprovisioning(
    api_client: AsyncClient,
) -> None:
    admin_headers, _ = await _login_admin(api_client)

    tok_resp = await api_client.post(
        "/auth/scim/tokens",
        headers=admin_headers,
        json={"name": "Okta Directory Sync"},
    )
    assert tok_resp.status_code == 201
    scim_headers = {"Authorization": f"Bearer {tok_resp.json()['token']}"}

    # SCIM ServiceProviderConfig + Provision Alice
    spc = await api_client.get("/scim/v2/ServiceProviderConfig")
    assert spc.status_code == 200
    assert spc.json()["patch"]["supported"] is True

    create_u = await api_client.post(
        "/scim/v2/Users",
        headers=scim_headers,
        json={
            "userName": "alice@acme.io",
            "externalId": "okta-ext-alice",
            "name": {"givenName": "Alice", "familyName": "Security"},
            "active": True,
            "roles": [{"value": "approver"}],
        },
    )
    assert create_u.status_code == 201
    alice_id = create_u.json()["id"]

    # Create an active SSO/session token for Alice via direct session helper or Entra/Admin reset:
    # Check Alice appears in SCIM filter lookup
    filt = await api_client.get('/scim/v2/Users?filter=userName eq "alice@acme.io"', headers=scim_headers)
    assert filt.status_code == 200
    assert filt.json()["totalResults"] == 1

    # Give Alice a live session by updating her password via admin or verifying direct DB session creation
    from app.db import Organization, User, get_session_factory
    from app.services.session_service import issue_session_tokens
    from sqlalchemy import select

    async with get_session_factory()() as db:
        u = (await db.execute(select(User).where(User.id == alice_id))).scalar_one()
        org = (await db.execute(select(Organization))).scalar_one()
        alice_sess = await issue_session_tokens(
            db, user=u, organization=org, role="approver", auth_method="oidc", mfa_verified=True
        )
        await db.commit()

    alice_headers = {"Authorization": f"Bearer {alice_sess['access_token']}"}
    assert (await api_client.get("/auth/me", headers=alice_headers)).status_code == 200

    # SCIM Deprovisioning (`active: false`) IMMEDIATELY revokes Alice's live access JWT!
    patch_deprov = await api_client.patch(
        f"/scim/v2/Users/{alice_id}",
        headers=scim_headers,
        json={"Operations": [{"op": "replace", "path": "active", "value": False}]},
    )
    assert patch_deprov.status_code == 200
    assert patch_deprov.json()["active"] is False

    alice_after = await api_client.get("/auth/me", headers=alice_headers)
    assert alice_after.status_code == 401
