"""Secret redaction & deterministic Data Loss Prevention (DLP) helpers."""

from __future__ import annotations

import re
from typing import Any

_SECRET_KEY_NAMES = {
    "api_key",
    "apikey",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "client_secret",
    "password",
    "passwd",
    "private_key",
    "authorization",
    "bearer",
    "ssn",
    "credit_card",
    "card_number",
}

_DLP_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("trace_api_key", re.compile(r"trace_sk_[A-Za-z0-9_\-]{12,}")),
    ("api_secret", re.compile(r"\b(?:sk|pk|gsk)_(?:live|test|proj|or-v1-)?[A-Za-z0-9_\-]{16,}\b")),
    ("api_secret", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    (
        "jwt_token",
        re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b"),
    ),
    (
        "database_credentials",
        re.compile(r"\b(?:postgres|postgresql|mysql|mongodb(?:\+srv)?|redis)://[^:\s/]+:[^@\s]+@[^\s]+"),
    ),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
]

_PAN_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def _is_luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        num = int(ch)
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def scan_dlp_findings(data: Any) -> list[str]:
    """Scan nested tool arguments or outputs for sensitive credential/PII categories."""
    findings: list[str] = []

    def _scan_text(text: str) -> None:
        for category, pattern in _DLP_PATTERNS:
            if pattern.search(text) and category not in findings:
                findings.append(category)
        for match in _PAN_CANDIDATE_RE.finditer(text):
            digits = re.sub(r"[\s-]", "", match.group(0))
            if _is_luhn_valid(digits) and "payment_card" not in findings:
                findings.append("payment_card")
                break

    def _walk(node: Any) -> None:
        if isinstance(node, str):
            _scan_text(node)
        elif isinstance(node, dict):
            for key, val in node.items():
                if (
                    key.lower() in _SECRET_KEY_NAMES
                    and isinstance(val, str)
                    and len(val) >= 6
                    and not val.startswith("vault://")
                    and "sensitive_field_value" not in findings
                ):
                    findings.append("sensitive_field_value")
                _walk(val)
        elif isinstance(node, (list, tuple)):
            for item in node:
                _walk(item)

    _walk(data)
    return findings


def redact_string(value: str) -> str:
    """Mask common API keys, JWTs, DB URLs, SSNs, and Luhn payment cards inside free-form text."""
    redacted = value
    for _category, pattern in _DLP_PATTERNS:
        redacted = pattern.sub("***REDACTED***", redacted)

    def _mask_pan(match: re.Match[str]) -> str:
        digits = re.sub(r"[\s-]", "", match.group(0))
        if _is_luhn_valid(digits):
            return f"****-****-****-{digits[-4:]}"
        return match.group(0)

    redacted = _PAN_CANDIDATE_RE.sub(_mask_pan, redacted)
    return redacted


def redact_data(data: Any) -> Any:
    """Recursively redact sensitive keys and token strings before audit storage."""
    if isinstance(data, str):
        return redact_string(data)
    if isinstance(data, dict):
        result: dict[str, Any] = {}
        for k, v in data.items():
            if k.lower() in _SECRET_KEY_NAMES:
                result[k] = "***REDACTED***"
            else:
                result[k] = redact_data(v)
        return result
    if isinstance(data, list):
        return [redact_data(item) for item in data]
    if isinstance(data, tuple):
        return tuple(redact_data(item) for item in data)
    return data
