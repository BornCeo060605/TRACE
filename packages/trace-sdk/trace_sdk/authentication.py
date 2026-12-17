"""Agent authentication and signed request helpers for TRACE SDK."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time


class AgentCredentialAuth:
    """Builds authenticated headers with optional HMAC-SHA256 replay protection."""

    def __init__(self, agent_id: str, api_key: str) -> None:
        self.agent_id = agent_id
        self.api_key = api_key

    def build_headers(self, body_bytes: bytes = b"") -> dict[str, str]:
        timestamp = str(int(time.time()))
        nonce = secrets.token_hex(12)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "X-TRACE-Agent-ID": self.agent_id,
            "X-TRACE-Timestamp": timestamp,
            "X-TRACE-Nonce": nonce,
        }
        if self.api_key:
            signing_input = f"{timestamp}.{nonce}.".encode() + body_bytes
            signature = hmac.new(
                self.api_key.encode("utf-8"), signing_input, hashlib.sha256
            ).hexdigest()
            headers["X-TRACE-Signature"] = signature
        return headers
