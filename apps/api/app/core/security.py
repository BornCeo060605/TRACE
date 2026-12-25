"""Authentication, password hashing, short-lived JWTs, refresh tokens, TOTP MFA & SCIM/Agent credentials."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import bcrypt
import jwt

from app.core.config import get_settings


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    *,
    user_id: str,
    email: str,
    organization_id: str,
    role: str,
    session_id: str | None = None,
    mfa_verified: bool = False,
    amr: list[str] | None = None,
    expires_minutes: int | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=expires_minutes or settings.jwt_expire_minutes)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "org_id": organization_id,
        "role": role,
        "jti": secrets.token_hex(12),
        "purpose": "access",
        "mfa": mfa_verified,
        "amr": amr or ["pwd"],
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if session_id:
        payload["sid"] = session_id
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_signed_ephemeral_token(
    payload: dict[str, Any],
    *,
    purpose: str,
    expires_minutes: int = 10,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    body = {
        **payload,
        "purpose": purpose,
        "jti": secrets.token_hex(12),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(body, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])  # type: ignore[no-any-return]


def hash_secret_token(raw_secret: str) -> str:
    settings = get_settings()
    return hmac.new(
        settings.credential_hmac_pepper.encode(),
        raw_secret.encode(),
        hashlib.sha256,
    ).hexdigest()


def generate_agent_credential() -> tuple[str, str, str]:
    """Generate a one-time agent API credential: (plaintext_secret, prefix, hmac_sha256_hash)."""
    raw = f"trace_sk_{secrets.token_urlsafe(32)}"
    return raw, raw[:16], hash_secret_token(raw)


def hash_agent_credential(raw_secret: str) -> str:
    return hash_secret_token(raw_secret)


def verify_agent_credential(raw_secret: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_secret_token(raw_secret), stored_hash)


def generate_refresh_token() -> tuple[str, str]:
    """Generate rotating single-use refresh token: (plaintext, hmac_sha256_hash)."""
    raw = f"trace_rt_{secrets.token_urlsafe(40)}"
    return raw, hash_secret_token(raw)


def generate_scim_token() -> tuple[str, str, str]:
    """Generate SCIM 2.0 provisioning bearer token: (plaintext, prefix, hmac_sha256_hash)."""
    raw = f"trace_scim_{secrets.token_urlsafe(36)}"
    return raw, raw[:18], hash_secret_token(raw)


# RFC 6238 TOTP (Google Authenticator / Okta Verify / Microsoft Authenticator compatible)
def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_otpauth_uri(*, email: str, secret: str, issuer: str = "TRACE Security") -> str:
    label = quote(f"{issuer}:{email}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"


def _hotp_value(secret_b32: str, counter: int, digits: int = 6) -> str:
    padded = secret_b32.strip().upper()
    padded += "=" * ((8 - len(padded) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10**digits)).zfill(digits)


def generate_totp_code(secret_b32: str, for_time: int | None = None) -> str:
    ts = int(for_time if for_time is not None else time.time())
    return _hotp_value(secret_b32, ts // 30)


def verify_totp_code(secret_b32: str, code: str, *, window: int = 1, for_time: int | None = None) -> bool:
    clean = "".join(ch for ch in code if ch.isdigit())
    if len(clean) != 6:
        return False
    ts = int(for_time if for_time is not None else time.time())
    step = ts // 30
    for delta in range(-window, window + 1):
        if hmac.compare_digest(_hotp_value(secret_b32, step + delta), clean):
            return True
    return False
