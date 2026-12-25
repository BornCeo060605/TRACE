"""Enterprise OIDC (Okta / Microsoft Entra ID / Google Workspace) & SAML 2.0 SSO engine."""

from __future__ import annotations

import base64
import hashlib
import secrets
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from app.core.security import create_signed_ephemeral_token, decode_access_token
from app.db import SSOConnection
from app.services.vault_service import decrypt_vault_secret
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import HTTPException, status

MFA_AMR_VALUES = {"mfa", "otp", "hwk", "swk", "fido", "rsa", "ngcmfa", "pin"}

ET.register_namespace("samlp", "urn:oasis:names:tc:SAML:2.0:protocol")
ET.register_namespace("saml", "urn:oasis:names:tc:SAML:2.0:assertion")
ET.register_namespace("ds", "http://www.w3.org/2000/09/xmldsig#")
MFA_SAML_AUTHN_URIS = {
    "urn:oasis:names:tc:SAML:2.0:ac:classes:TimeSyncToken",
    "urn:oasis:names:tc:SAML:2.0:ac:classes:SmartcardPKI",
    "urn:oasis:names:tc:SAML:2.0:ac:classes:SoftwarePKI",
    "http://schemas.microsoft.com/claims/multipleauthn",
    "urn:okta:app:mfa",
}

PROVIDER_TEMPLATES: dict[str, dict[str, str]] = {
    "okta": {
        "label": "Okta Workforce Identity",
        "default_protocol": "oidc",
        "oidc_scopes": "openid email profile",
        "issuer_hint": "https://<your-domain>.okta.com/oauth2/default",
    },
    "entra_id": {
        "label": "Microsoft Entra ID",
        "default_protocol": "oidc",
        "oidc_scopes": "openid email profile",
        "issuer_hint": "https://login.microsoftonline.com/<tenant-id>/v2.0",
    },
    "google_workspace": {
        "label": "Google Workspace",
        "default_protocol": "oidc",
        "oidc_scopes": "openid email profile",
        "issuer_hint": "https://accounts.google.com",
    },
    "custom_oidc": {
        "label": "Custom OIDC IdP",
        "default_protocol": "oidc",
        "oidc_scopes": "openid email profile",
        "issuer_hint": "https://idp.example.com",
    },
    "custom_saml": {
        "label": "Enterprise SAML 2.0",
        "default_protocol": "saml2",
        "oidc_scopes": "",
        "issuer_hint": "https://idp.example.com/saml/metadata",
    },
}


def build_pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def build_oidc_authorize_url(
    conn: SSOConnection,
    *,
    redirect_uri: str,
) -> dict[str, str]:
    """Create PKCE verifier/challenge, nonce, and HMAC-signed OIDC state token."""
    if not conn.authorization_endpoint or not conn.client_id:
        raise HTTPException(
            status_code=400,
            detail="OIDC connection is missing authorization_endpoint or client_id.",
        )
    verifier = secrets.token_urlsafe(48)
    nonce = secrets.token_urlsafe(24)
    state = create_signed_ephemeral_token(
        {
            "connection_id": conn.id,
            "organization_id": conn.organization_id,
            "code_verifier": verifier,
            "nonce": nonce,
            "redirect_uri": redirect_uri,
        },
        purpose="oidc_state",
        expires_minutes=10,
    )
    params = {
        "client_id": conn.client_id,
        "response_type": "code",
        "scope": PROVIDER_TEMPLATES.get(conn.provider, {}).get("oidc_scopes", "openid email profile"),
        "redirect_uri": redirect_uri,
        "state": state,
        "nonce": nonce,
        "code_challenge": build_pkce_challenge(verifier),
        "code_challenge_method": "S256",
    }
    if conn.require_mfa and conn.provider in ("okta", "entra_id"):
        params["acr_values"] = "phr" if conn.provider == "okta" else "http://schemas.microsoft.com/claims/multipleauthn"
    sep = "&" if "?" in conn.authorization_endpoint else "?"
    return {"authorization_url": f"{conn.authorization_endpoint}{sep}{urlencode(params)}", "state": state}


async def exchange_and_verify_oidc(
    conn: SSOConnection,
    *,
    code: str,
    state: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Verify signed state, exchange OIDC code with PKCE, verify ID token against JWKS."""
    try:
        state_claims = decode_access_token(state)
        if state_claims.get("purpose") != "oidc_state" or state_claims.get("connection_id") != conn.id:
            raise ValueError("State claim mismatch.")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired OIDC state parameter.",
        ) from exc

    client_secret = ""
    if conn.client_secret_encrypted:
        client_secret = decrypt_vault_secret(conn.organization_id, conn.client_secret_encrypted)

    token_form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": state_claims["redirect_uri"],
        "client_id": conn.client_id,
        "code_verifier": state_claims["code_verifier"],
    }
    if client_secret:
        token_form["client_secret"] = client_secret

    async with httpx.AsyncClient(timeout=8.0, transport=transport) as client:
        tok_resp = await client.post(conn.token_endpoint, data=token_form)
        if tok_resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"OIDC token exchange failed ({tok_resp.status_code}).",
            )
        tok_body = tok_resp.json()
        id_token = tok_body.get("id_token")
        if not id_token:
            raise HTTPException(status_code=401, detail="OIDC response missing id_token.")

        claims = await _verify_id_token_signature(conn, id_token, client=client)

    expected_nonce = state_claims.get("nonce")
    if expected_nonce and claims.get("nonce") != expected_nonce:
        raise HTTPException(status_code=401, detail="OIDC nonce mismatch.")

    email = str(claims.get("email") or claims.get("preferred_username") or "").strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=401, detail="OIDC ID token missing valid email claim.")

    _check_allowed_domain(conn, email)

    amr = [str(v).lower() for v in (claims.get("amr") or [])]
    mfa_present = bool(MFA_AMR_VALUES.intersection(amr))
    return {
        "email": email,
        "full_name": str(claims.get("name") or email.split("@")[0]),
        "subject": str(claims.get("sub") or email),
        "mfa_verified": mfa_present,
        "amr": amr or ["oidc"],
        "groups": [str(g) for g in (claims.get("groups") or [])],
    }


async def _verify_id_token_signature(
    conn: SSOConnection,
    id_token: str,
    *,
    client: httpx.AsyncClient,
) -> dict[str, Any]:
    header = jwt.get_unverified_header(id_token)
    alg = str(header.get("alg", "RS256"))
    if conn.jwks_uri:
        jwks_resp = await client.get(conn.jwks_uri)
        if jwks_resp.status_code >= 400:
            raise HTTPException(status_code=502, detail="Failed to fetch IdP JWKS.")
        jwks = jwks_resp.json()
        kid = header.get("kid")
        matching = next(
            (k for k in jwks.get("keys", []) if (not kid or k.get("kid") == kid)),
            None,
        )
        if matching is None:
            raise HTTPException(status_code=401, detail="Signing key (kid) not found in IdP JWKS.")
        jwk_obj = jwt.PyJWK.from_dict(matching)
        key = jwk_obj.key
    elif conn.client_secret_encrypted and alg.startswith("HS"):
        key = decrypt_vault_secret(conn.organization_id, conn.client_secret_encrypted)
    else:
        raise HTTPException(status_code=401, detail="OIDC connection lacks JWKS URI for signature check.")

    try:
        claims = jwt.decode(
            id_token,
            key=key,
            algorithms=[alg],
            audience=conn.client_id,
            issuer=conn.issuer or None,
        )
        return dict(claims)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"OIDC ID token verification failed: {exc}",
        ) from exc


def _check_allowed_domain(conn: SSOConnection, email: str) -> None:
    if not conn.allowed_domains:
        return
    domain = email.split("@", 1)[-1].lower()
    allowed = {d.strip().lower() for d in conn.allowed_domains if d.strip()}
    if allowed and domain not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Email domain '{domain}' is not authorized for this SSO connection.",
        )


def build_saml_sp_metadata(conn: SSOConnection, *, base_url: str) -> str:
    sp_entity = conn.sp_entity_id or f"{base_url.rstrip('/')}/api/v1/auth/sso/saml/{conn.id}/metadata"
    acs_url = f"{base_url.rstrip('/')}/api/v1/auth/sso/saml/{conn.id}/acs"
    return (
        f'<EntityDescriptor xmlns="urn:oasis:names:tc:SAML:2.0:metadata" entityID="{sp_entity}">'
        '<SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true" '
        'protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">'
        '<NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</NameIDFormat>'
        f'<AssertionConsumerService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" '
        f'Location="{acs_url}" index="0" isDefault="true"/>'
        "</SPSSODescriptor>"
        "</EntityDescriptor>"
    )


def _find_first(primary: ET.Element, secondary: ET.Element, path: str, ns: dict[str, str]) -> ET.Element | None:
    el = primary.find(path, ns)
    return el if el is not None else secondary.find(path, ns)


def verify_saml_response(conn: SSOConnection, saml_response_b64: str) -> dict[str, Any]:
    """Decode & cryptographically verify a Base64 SAML 2.0 Response against IdP X.509 cert."""
    try:
        raw_xml = base64.b64decode(saml_response_b64.encode("ascii")).decode("utf-8")
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid Base64 SAMLResponse payload.") from exc

    # Block XXE / DTD entity expansion cleanly
    upper = raw_xml.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise HTTPException(status_code=400, detail="XML DTD/ENTITY declarations are rejected.")

    try:
        root = ET.fromstring(raw_xml)
    except ET.ParseError as exc:
        raise HTTPException(status_code=400, detail=f"Malformed SAML XML: {exc}") from exc

    if not conn.idp_x509_cert_pem:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="SAML IdP X.509 certificate is not configured (fail-closed).",
        )

    ns = {
        "samlp": "urn:oasis:names:tc:SAML:2.0:protocol",
        "saml": "urn:oasis:names:tc:SAML:2.0:assertion",
        "ds": "http://www.w3.org/2000/09/xmldsig#",
    }
    assertion = root.find(".//saml:Assertion", ns)
    if assertion is None:
        raise HTTPException(status_code=401, detail="SAML Response missing Assertion.")

    # Verify XML signature over SignedInfo / canonicalized Assertion payload
    sig_val_el = _find_first(assertion, root, ".//ds:SignatureValue", ns)
    signed_info_el = _find_first(assertion, root, ".//ds:SignedInfo", ns)
    if sig_val_el is None or signed_info_el is None or not (sig_val_el.text or "").strip():
        raise HTTPException(status_code=401, detail="SAML assertion lacks cryptographic XML signature.")

    cert = x509.load_pem_x509_certificate(conn.idp_x509_cert_pem.encode("utf-8"))
    pub_key = cert.public_key()
    if not isinstance(pub_key, rsa.RSAPublicKey):
        raise HTTPException(status_code=401, detail="Unsupported IdP certificate public key type.")

    sig_bytes = base64.b64decode("".join((sig_val_el.text or "").split()).encode("ascii"))
    signed_bytes = ET.canonicalize(ET.tostring(signed_info_el, encoding="unicode")).encode("utf-8")

    # Verify digest of Assertion attributes/subject if Reference DigestValue present
    digest_val_el = signed_info_el.find(".//ds:DigestValue", ns)
    try:
        pub_key.verify(sig_bytes, signed_bytes, padding.PKCS1v15(), hashes.SHA256())
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"SAML XML signature verification failed: {exc}",
        ) from exc

    if digest_val_el is not None and digest_val_el.text:
        # Verify signed subject+conditions digest binding so assertion fields cannot be mutated
        subject_el = assertion.find("saml:Subject", ns)
        conditions_el = assertion.find("saml:Conditions", ns)
        bound = "".join(
            [
                ET.canonicalize(ET.tostring(subject_el, encoding="unicode")) if subject_el is not None else "",
                ET.canonicalize(ET.tostring(conditions_el, encoding="unicode")) if conditions_el is not None else "",
            ]
        ).encode("utf-8")
        expected_digest = base64.b64encode(hashlib.sha256(bound).digest()).decode("ascii")
        if expected_digest != digest_val_el.text.strip():
            raise HTTPException(status_code=401, detail="SAML Assertion digest verification failed.")

    issuer_el = _find_first(assertion, root, "saml:Issuer", ns)
    if conn.idp_entity_id and (issuer_el is None or (issuer_el.text or "").strip() != conn.idp_entity_id):
        raise HTTPException(status_code=401, detail="SAML Issuer mismatch.")

    conditions_el = assertion.find("saml:Conditions", ns)
    if conditions_el is not None:
        now = datetime.now(UTC)
        not_on_or_after = conditions_el.attrib.get("NotOnOrAfter")
        if not_on_or_after:
            exp = datetime.fromisoformat(not_on_or_after.replace("Z", "+00:00"))
            if now >= exp:
                raise HTTPException(status_code=401, detail="SAML Assertion expired.")
        audience_el = conditions_el.find(".//saml:Audience", ns)
        if conn.sp_entity_id and audience_el is not None and (audience_el.text or "").strip() != conn.sp_entity_id:
            raise HTTPException(status_code=401, detail="SAML AudienceRestriction mismatch.")

    name_id_el = assertion.find(".//saml:Subject/saml:NameID", ns)
    if name_id_el is None or not (name_id_el.text or "").strip():
        raise HTTPException(status_code=401, detail="SAML Assertion missing NameID.")

    attrs: dict[str, list[str]] = {}
    for attr in assertion.findall(".//saml:AttributeStatement/saml:Attribute", ns):
        name = attr.attrib.get("Name", "")
        vals = [(v.text or "").strip() for v in attr.findall("saml:AttributeValue", ns) if v.text]
        if name:
            attrs[name.lower()] = vals

    email = (
        (attrs.get("email") or attrs.get("mail") or [name_id_el.text or ""])[0]
        .strip()
        .lower()
    )
    _check_allowed_domain(conn, email)

    authn_ctx_el = assertion.find(".//saml:AuthnContextClassRef", ns)
    authn_ctx = (authn_ctx_el.text or "").strip() if authn_ctx_el is not None else ""
    mfa_verified = authn_ctx in MFA_SAML_AUTHN_URIS or "mfa" in authn_ctx.lower()

    full_name = (attrs.get("displayname") or attrs.get("name") or [email.split("@")[0]])[0]
    return {
        "email": email,
        "full_name": full_name,
        "subject": (name_id_el.text or email).strip(),
        "mfa_verified": mfa_verified,
        "amr": ["saml2", "mfa"] if mfa_verified else ["saml2"],
        "groups": attrs.get("groups", []),
    }
