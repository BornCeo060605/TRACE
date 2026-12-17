"""ProtectedTool class enforcing TRACE gateway mediation around any Python tool."""

from __future__ import annotations

from collections.abc import Callable
from trace import OperationType, ResourceSensitivity, ToolDefinition
from typing import Any

from trace_sdk.client import TraceClient


class ProtectedTool:
    """Wraps an existing callable so it can only execute through TRACE."""

    def __init__(
        self,
        *,
        client: TraceClient,
        name: str,
        func: Callable[..., Any],
        operation: OperationType = OperationType.EXECUTE,
        sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL,
        description: str = "",
        category: str = "custom",
        input_schema: dict[str, Any] | None = None,
        resource_arg: str = "path",
        framework: str = "custom_python",
    ) -> None:
        self.client = client
        self.name = name
        self._func = func
        self.operation = operation
        self.sensitivity = sensitivity
        self.resource_arg = resource_arg
        self.framework = framework
        self.definition = ToolDefinition(
            tool_name=name,
            description=description or (func.__doc__ or ""),
            category=category,
            default_operation=operation,
            default_sensitivity=sensitivity,
            input_schema=input_schema or {"type": "object"},
        )
        # Register with TRACE client; keep _func encapsulated
        self.client.register_tool(self.definition, executor=lambda args: self._func(**args))

    async def arun(self, **kwargs: Any) -> Any:
        target_resource = str(kwargs.get(self.resource_arg, kwargs.get("target", "")))
        return await self.client.invoke_tool(
            tool_name=self.name,
            operation=self.operation,
            arguments=kwargs,
            target_resource=target_resource,
            resource_sensitivity=self.sensitivity,
            framework=self.framework,
        )

    def run(self, **kwargs: Any) -> Any:
        target_resource = str(kwargs.get(self.resource_arg, kwargs.get("target", "")))
        return self.client.invoke_tool_sync(
            tool_name=self.name,
            operation=self.operation,
            arguments=kwargs,
            target_resource=target_resource,
            resource_sensitivity=self.sensitivity,
            framework=self.framework,
        )

    def __call__(self, **kwargs: Any) -> Any:
        return self.run(**kwargs)
