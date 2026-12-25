"""HMAC-SHA256 signed real-time security webhook notifications (Slack / SIEM / SOAR)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from typing import Any

import httpx
from app.core.config import get_settings

logger = logging.getLogger("trace.webhook")


def build_signed_webhook(
    *,
    organization_id: str,
    event_type: str,
    payload: dict[str, Any],
    secret: str,
    timestamp: int | None = None,
) -> tuple[bytes, dict[str, str]]:
    """Build canonical JSON payload and HMAC-SHA256 signature headers."""
    ts = int(timestamp if timestamp is not None else time.time())
    envelope = {
        "event_type": event_type,
        "organization_id": organization_id,
        "timestamp": ts,
        "data": payload,
    }
    body = json.dumps(envelope, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    mac = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    headers = {
        "Content-Type": "application/json",
        "X-TRACE-Event": event_type,
        "X-TRACE-Timestamp": str(ts),
        "X-TRACE-Signature-256": f"sha256={mac}",
    }
    return body, headers


def verify_webhook_signature(body: bytes, signature_header: str, secret: str) -> bool:
    """Constant-time verification helper for webhook receivers."""
    if not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature_header, expected)


async def dispatch_security_alert(
    *,
    organization_id: str,
    event_type: str,
    payload: dict[str, Any],
    webhook_url: str | None = None,
    secret: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bool:
    """Deliver a signed alert webhook without ever blocking or failing gateway execution."""
    settings = get_settings()
    target_url = (webhook_url if webhook_url is not None else settings.alert_webhook_url).strip()
    if not target_url:
        return False
    signing_secret = (
        secret
        if secret is not None
        else (settings.alert_webhook_secret or settings.credential_hmac_pepper)
    )
    body, headers = build_signed_webhook(
        organization_id=organization_id,
        event_type=event_type,
        payload=payload,
        secret=signing_secret,
    )
    try:
        async with httpx.AsyncClient(timeout=3.0, transport=transport) as client:
            resp = await client.post(target_url, content=body, headers=headers)
            return resp.status_code < 400
    except Exception as exc:
        logger.warning("Failed delivering TRACE security webhook (%s): %s", event_type, exc)
        return False
