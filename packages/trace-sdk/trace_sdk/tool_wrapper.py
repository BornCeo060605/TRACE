"""Decorator helper to protect Python tool functions with TRACE."""

from __future__ import annotations

from collections.abc import Callable
from trace import OperationType, ResourceSensitivity
from typing import Any

from trace_sdk.client import TraceClient
from trace_sdk.protected_tool import ProtectedTool


def protect_tool(
    client: TraceClient,
    *,
    name: str | None = None,
    operation: OperationType = OperationType.EXECUTE,
    sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL,
    category: str = "custom",
    input_schema: dict[str, Any] | None = None,
    resource_arg: str = "path",
    framework: str = "custom_python",
) -> Callable[[Callable[..., Any]], ProtectedTool]:
    """Decorator returning a ProtectedTool routed through TRACE."""

    def decorator(func: Callable[..., Any]) -> ProtectedTool:
        return ProtectedTool(
            client=client,
            name=name or func.__name__,
            func=func,
            operation=operation,
            sensitivity=sensitivity,
            category=category,
            input_schema=input_schema,
            resource_arg=resource_arg,
            framework=framework,
        )

    return decorator
