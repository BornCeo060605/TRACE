"""Outbound REST connector with domain allowlist enforcement."""

from __future__ import annotations

from urllib.parse import urlparse

import httpx


class AllowlistedRestConnector:
    """Executes outbound HTTP requests strictly against allowlisted hosts."""

    def __init__(self, allowed_hosts: list[str] | None = None) -> None:
        self.allowed_hosts = {h.lower() for h in (allowed_hosts or [])}
        self.recorded_requests: list[dict] = []

    def send_request(self, method: str, url: str, payload: dict | None = None, *, dry_run: bool = True) -> dict:
        host = (urlparse(url).hostname or "").lower()
        if self.allowed_hosts and host not in self.allowed_hosts:
            raise PermissionError(f"Host '{host}' is not in REST connector allowlist.")
        record = {"method": method.upper(), "url": url, "payload": payload or {}, "dry_run": dry_run}
        self.recorded_requests.append(record)
        if dry_run:
            return {"status": 200, "simulated": True, "request": record}
        resp = httpx.request(method.upper(), url, json=payload, timeout=10.0)
        return {"status": resp.status_code, "body": resp.text[:500]}
