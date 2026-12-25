"""Standard action request, intent anchor, capability, policy, and decision contracts."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from trace.contracts.enums import (
    ApprovalStatus,
    DecisionType,
    OperationType,
    PolicyEffect,
    ResourceSensitivity,
    RiskLevel,
)
from trace.contracts.provenance import SourceEvidence
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


def compute_action_hash(
    agent_id: str,
    task_id: str,
    tool_name: str,
    operation: str,
    target_resource: str,
    arguments: dict[str, Any],
    policy_version: str = "",
) -> str:
    """Deterministic SHA-256 hash binding an approval to exact action and policy context."""
    canonical = json.dumps(
        {
            "agent_id": agent_id,
            "task_id": task_id,
            "tool_name": tool_name,
            "operation": operation,
            "target_resource": target_resource,
            "arguments": arguments,
            "policy_version": policy_version,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IntentAnchor(BaseModel):
    """Persistent anchor representing the original authorized user task."""

    task_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    agent_id: str
    organization_id: str
    original_user_task: str
    authorized_objectives: list[str] = Field(default_factory=list)
    allowed_resource_scopes: list[str] = Field(default_factory=list)
    allowed_operations: list[OperationType] = Field(default_factory=list)
    prohibited_objectives: list[str] = Field(default_factory=list)
    similarity_threshold: float = 0.25
    created_at: datetime = Field(default_factory=utc_now)


class ActionRequest(BaseModel):
    """Framework-agnostic standard request submitted to TRACE Core before tool execution."""

    request_id: str = Field(default_factory=lambda: str(uuid4()))
    organization_id: str
    agent_id: str
    session_id: str
    task_id: str
    framework: str = "custom_python"
    tool_name: str
    operation: OperationType
    target_resource: str = ""
    resource_sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL
    arguments: dict[str, Any] = Field(default_factory=dict)
    influencing_source_ids: list[str] = Field(default_factory=list)
    action_rationale: str = ""
    approval_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=utc_now)


class IntentAssessment(BaseModel):
    """Result of evaluating proposed action alignment against the IntentAnchor."""

    aligned: bool
    alignment_score: float = Field(ge=0.0, le=1.0)
    scope_deviation_detected: bool = False
    unexpected_resource_access: bool = False
    objective_shift_detected: bool = False
    reasons: list[str] = Field(default_factory=list)
    signals: dict[str, Any] = Field(default_factory=dict)


class CapabilityRule(BaseModel):
    """Explicit capability or restriction granted to an agent."""

    rule_id: str = Field(default_factory=lambda: str(uuid4()))
    agent_id: str
    tool_name: str = "*"
    allowed_operations: list[OperationType] = Field(default_factory=list)
    denied_operations: list[OperationType] = Field(default_factory=list)
    approval_required_operations: list[OperationType] = Field(default_factory=list)
    allowed_resource_patterns: list[str] = Field(default_factory=list)
    denied_resource_patterns: list[str] = Field(default_factory=list)
    max_sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL
    expires_at: datetime | None = None


class AuthorityAssessment(BaseModel):
    """Result of capability-based authorization evaluation."""

    authorized: bool
    requires_approval: bool = False
    explicitly_denied: bool = False
    matched_rule_ids: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class PolicyRule(BaseModel):
    """Deterministic organizational security rule."""

    rule_id: str
    name: str
    description: str = ""
    priority: int = 100
    effect: PolicyEffect
    enabled: bool = True
    conditions: dict[str, Any] = Field(default_factory=dict)
    reason_template: str = ""


class SecurityPolicy(BaseModel):
    """Versioned organizational security policy."""

    policy_id: str
    name: str
    version: str = "1.0.0"
    description: str = ""
    enforcement_mode: Literal["ENFORCE", "SHADOW"] = "ENFORCE"
    default_effect: PolicyEffect = PolicyEffect.BLOCK
    rules: list[PolicyRule] = Field(default_factory=list)


class SecurityDecision(BaseModel):
    """Complete immutable security decision produced by TRACE Core."""

    decision_id: str = Field(default_factory=lambda: str(uuid4()))
    request_id: str
    organization_id: str
    agent_id: str
    session_id: str
    task_id: str
    tool_name: str
    requested_operation: OperationType
    target_resource: str
    decision: DecisionType
    risk_level: RiskLevel
    risk_score: float = Field(ge=0.0, le=100.0)
    source_evidence: SourceEvidence
    intent_assessment: IntentAssessment
    authority_assessment: AuthorityAssessment
    policy_id: str
    policy_version: str
    matched_policy_rules: list[str] = Field(default_factory=list)
    decision_reason: str
    requires_approval: bool = False
    approval_id: str | None = None
    action_hash: str = ""
    shadow_mode: bool = False
    would_block_decision: DecisionType | None = None
    dlp_findings: list[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=utc_now)


class ApprovalRequestRecord(BaseModel):
    """Pending or resolved human approval bound to an exact ActionRequest hash."""

    approval_id: str = Field(default_factory=lambda: str(uuid4()))
    decision_id: str
    organization_id: str
    agent_id: str
    session_id: str
    task_id: str
    tool_name: str
    requested_operation: OperationType
    target_resource: str
    arguments: dict[str, Any]
    original_user_task: str
    source_evidence: SourceEvidence
    risk_level: RiskLevel
    reason: str
    policy_id: str
    policy_version: str
    action_hash: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    reviewer_id: str | None = None
    reviewer_comment: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    decided_at: datetime | None = None
    expires_at: datetime | None = None


class AuditEvent(BaseModel):
    """Append-only hash-chained audit record separated from operational tables."""

    event_id: str = Field(default_factory=lambda: str(uuid4()))
    organization_id: str
    agent_id: str
    session_id: str
    task_id: str
    event_type: str
    decision_id: str | None = None
    tool_name: str | None = None
    decision: DecisionType | None = None
    risk_level: RiskLevel | None = None
    policy_id: str | None = None
    policy_version: str | None = None
    actor_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    prev_hash: str = "GENESIS"
    event_hash: str = ""
    timestamp: datetime = Field(default_factory=utc_now)


class ExecutionResult(BaseModel):
    """Result returned by the Controlled Execution Gateway."""

    request_id: str
    decision: SecurityDecision
    executed: bool
    output: Any = None
    error: str | None = None
    approval_request: ApprovalRequestRecord | None = None
    execution_duration_ms: float = 0.0
    graph_trace: list[str] = Field(default_factory=list)
    trace_id: str = ""
    stage_spans: list[dict[str, Any]] = Field(default_factory=list)
    response_tainted: bool = False
    response_injection_signals: list[str] = Field(default_factory=list)
