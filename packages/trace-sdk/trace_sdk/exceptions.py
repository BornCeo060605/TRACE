"""TRACE SDK exceptions."""

from trace.exceptions import (
    ApprovalInvalidatedError,
    ApprovalRequiredError,
    AuthenticationError,
    GatewayBypassError,
    GatewayUnavailableError,
    PolicyDeniedError,
    TraceError,
    ValidationError,
)


class RemoteGatewayError(GatewayUnavailableError):
    """Raised when communication with a remote TRACE server fails (fail-closed)."""


__all__ = [
    "ApprovalInvalidatedError",
    "ApprovalRequiredError",
    "AuthenticationError",
    "GatewayBypassError",
    "GatewayUnavailableError",
    "PolicyDeniedError",
    "RemoteGatewayError",
    "TraceError",
    "ValidationError",
]
