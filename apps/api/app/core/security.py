"""Authentication, password hashing, JWT tokens, and HMAC-hashed agent credentials."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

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
    expires_minutes: int | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=expires_minutes or settings.jwt_expire_minutes)
    payload = {
        "sub": user_id,
        "email": email,
        "org_id": organization_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])  # type: ignore[no-any-return]


def generate_agent_credential() -> tuple[str, str, str]:
    """Generate a one-time agent API credential: (plaintext_secret, prefix, hmac_sha256_hash)."""
    raw = f"trace_sk_{secrets.token_urlsafe(32)}"
    prefix = raw[:16]
    return raw, prefix, hash_agent_credential(raw)


def hash_agent_credential(raw_secret: str) -> str:
    settings = get_settings()
    return hmac.new(
        settings.credential_hmac_pepper.encode("utf-8"),
        raw_secret.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_agent_credential(raw_secret: str, stored_hash: str) -> bool:
    candidate = hash_agent_credential(raw_secret)
    return hmac.compare_digest(candidate, stored_hash)
