"""TRACE Python SDK."""

from trace_sdk.authentication import AgentCredentialAuth
from trace_sdk.client import TraceClient
from trace_sdk.config import TraceConfig
from trace_sdk.context import TraceContext, TraceRunState
from trace_sdk.exceptions import (
    ApprovalInvalidatedError,
    ApprovalRequiredError,
    AuthenticationError,
    GatewayBypassError,
    GatewayUnavailableError,
    PolicyDeniedError,
    RemoteGatewayError,
    TraceError,
    ValidationError,
)
from trace_sdk.protected_tool import ProtectedTool
from trace_sdk.tool_wrapper import protect_tool

__all__ = [
    "AgentCredentialAuth",
    "ApprovalInvalidatedError",
    "ApprovalRequiredError",
    "AuthenticationError",
    "GatewayBypassError",
    "GatewayUnavailableError",
    "PolicyDeniedError",
    "ProtectedTool",
    "RemoteGatewayError",
    "TraceClient",
    "TraceConfig",
    "TraceContext",
    "TraceError",
    "TraceRunState",
    "ValidationError",
    "protect_tool",
]
