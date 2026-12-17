"""Structured security and governance exceptions for TRACE Core."""

from __future__ import annotations

from typing import Any


class TraceError(Exception):
    """Base exception for all TRACE errors."""

    def __init__(self, message: str, code: str = "TRACE_ERROR", details: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


class PolicyDeniedError(TraceError):
    """Raised when an action is blocked by TRACE policy or capability controls."""

    def __init__(
        self,
        message: str,
        decision_id: str = "",
        policy_id: str = "",
        risk_level: str = "HIGH",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message, code="POLICY_DENIED", details=details)
        self.decision_id = decision_id
        self.policy_id = policy_id
        self.risk_level = risk_level


class ApprovalRequiredError(TraceError):
    """Raised when an action is halted pending human approval."""

    def __init__(
        self,
        message: str,
        approval_id: str,
        decision_id: str = "",
        action_hash: str = "",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message, code="HUMAN_APPROVAL_REQUIRED", details=details)
        self.approval_id = approval_id
        self.decision_id = decision_id
        self.action_hash = action_hash


class ApprovalInvalidatedError(TraceError):
    """Raised when a previously granted approval no longer matches the action context."""

    def __init__(self, message: str, approval_id: str = "", details: dict[str, Any] | None = None):
        super().__init__(message, code="APPROVAL_INVALIDATED", details=details)
        self.approval_id = approval_id


class GatewayBypassError(TraceError):
    """Raised when an agent attempts to invoke a protected tool outside the TRACE gateway."""

    def __init__(self, message: str, tool_name: str = "", details: dict[str, Any] | None = None):
        super().__init__(message, code="GATEWAY_BYPASS_DETECTED", details=details)
        self.tool_name = tool_name


class GatewayUnavailableError(TraceError):
    """Raised to enforce fail-closed behavior when the security gateway cannot evaluate a request."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, code="GATEWAY_UNAVAILABLE_FAIL_CLOSED", details=details)


class ValidationError(TraceError):
    """Raised when tool arguments, schemas, or contracts fail validation."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, code="VALIDATION_ERROR", details=details)


class AuthenticationError(TraceError):
    """Raised when agent or reviewer authentication fails."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, code="AUTHENTICATION_ERROR", details=details)
