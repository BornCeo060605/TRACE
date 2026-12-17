"""Immutable append-only hash-chained Audit Logger."""

from __future__ import annotations

import hashlib
import json
from trace.contracts.actions import AuditEvent
from trace.contracts.enums import DecisionType, RiskLevel
from trace.execution.redaction import redact_data
from typing import Any


def _compute_event_hash(event: AuditEvent) -> str:
    body = {
        "event_id": event.event_id,
        "organization_id": event.organization_id,
        "agent_id": event.agent_id,
        "session_id": event.session_id,
        "task_id": event.task_id,
        "event_type": event.event_type,
        "decision_id": event.decision_id,
        "tool_name": event.tool_name,
        "decision": event.decision.value if event.decision else None,
        "risk_level": event.risk_level.value if event.risk_level else None,
        "policy_id": event.policy_id,
        "policy_version": event.policy_version,
        "actor_id": event.actor_id,
        "payload": event.payload,
        "prev_hash": event.prev_hash,
        "timestamp": event.timestamp.isoformat(),
    }
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class AuditLogger:
    """Append-only audit log with cryptographic hash chaining.

    Note: Application-level append-only lists/tables prevent accidental mutation
    in normal code paths, whereas production tamper-resistance requires WORM
    storage or external hash-root anchoring.
    """

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    def append(
        self,
        *,
        organization_id: str,
        agent_id: str,
        session_id: str,
        task_id: str,
        event_type: str,
        decision_id: str | None = None,
        tool_name: str | None = None,
        decision: DecisionType | None = None,
        risk_level: RiskLevel | None = None,
        policy_id: str | None = None,
        policy_version: str | None = None,
        actor_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> AuditEvent:
        prev_hash = self._events[-1].event_hash if self._events else "GENESIS"
        safe_payload = redact_data(payload or {})
        event = AuditEvent(
            organization_id=organization_id,
            agent_id=agent_id,
            session_id=session_id,
            task_id=task_id,
            event_type=event_type,
            decision_id=decision_id,
            tool_name=tool_name,
            decision=decision,
            risk_level=risk_level,
            policy_id=policy_id,
            policy_version=policy_version,
            actor_id=actor_id,
            payload=safe_payload,
            prev_hash=prev_hash,
        )
        event.event_hash = _compute_event_hash(event)
        self._events.append(event)
        return event

    def list_events(self, organization_id: str | None = None) -> list[AuditEvent]:
        if organization_id is None:
            return list(self._events)
        return [e for e in self._events if e.organization_id == organization_id]

    def verify_chain(self) -> tuple[bool, str | None]:
        """Verify hash-chain integrity across all recorded audit events."""
        expected_prev = "GENESIS"
        for idx, event in enumerate(self._events):
            if event.prev_hash != expected_prev:
                return False, f"Broken prev_hash at index {idx} (event {event.event_id})."
            recomputed = _compute_event_hash(event)
            if event.event_hash != recomputed:
                return False, f"Hash mismatch at index {idx} (event {event.event_id})."
            expected_prev = event.event_hash
        return True, None
