"""Secret redaction utilities to prevent credential leakage in logs, audit events, and responses."""

from __future__ import annotations

import re
from typing import Any

_SECRET_KEY_NAMES = frozenset(
    {
        "api_key",
        "apikey",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "secret_key",
        "password",
        "passwd",
        "private_key",
        "authorization",
        "credential",
        "client_secret",
    }
)

_SECRET_VALUE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"trace_sk_[A-Za-z0-9_\-]{12,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"gsk_[A-Za-z0-9_\-]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"-----BEGIN\s+(?:RSA\s+|EC\s+|OPENSSH\s+)?PRIVATE\s+KEY-----"),
]


def redact_string(value: str) -> str:
    redacted = value
    for pattern in _SECRET_VALUE_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def redact_data(data: Any, key_hint: str = "") -> Any:
    """Recursively redact sensitive keys and secret-like values."""
    if key_hint and key_hint.lower() in _SECRET_KEY_NAMES:
        return "[REDACTED]"
    if isinstance(data, str):
        return redact_string(data)
    if isinstance(data, dict):
        return {str(k): redact_data(v, key_hint=str(k)) for k, v in data.items()}
    if isinstance(data, list):
        return [redact_data(item) for item in data]
    if isinstance(data, tuple):
        return tuple(redact_data(item) for item in data)
    return data
