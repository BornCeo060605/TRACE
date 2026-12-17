"""Controlled tool registry and timeout-safe executor."""

from __future__ import annotations

import asyncio
import inspect
from trace.exceptions import GatewayBypassError, ValidationError
from trace.models.tool import ToolCallable, ToolDefinition
from typing import Any


class ToolRegistry:
    """Registers tool definitions and their protected backend callables."""

    def __init__(self) -> None:
        self._definitions: dict[str, ToolDefinition] = {}
        self._executors: dict[str, ToolCallable] = {}

    def register(
        self,
        definition: ToolDefinition,
        executor: ToolCallable | None = None,
    ) -> None:
        self._definitions[definition.tool_name] = definition
        if executor is not None:
            self._executors[definition.tool_name] = executor

    def get_definition(self, tool_name: str) -> ToolDefinition | None:
        return self._definitions.get(tool_name)

    def get_executor(self, tool_name: str) -> ToolCallable | None:
        return self._executors.get(tool_name)

    def list_tools(self) -> list[ToolDefinition]:
        return list(self._definitions.values())

    def require_registered(self, tool_name: str) -> ToolDefinition:
        defn = self._definitions.get(tool_name)
        if defn is None:
            raise ValidationError(
                f"Tool '{tool_name}' is not registered with the TRACE gateway.",
                details={"tool_name": tool_name},
            )
        return defn

    async def execute_verified(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        gateway_authorized: bool = False,
    ) -> Any:
        """Execute a registered tool only when invoked with verified gateway authorization."""
        if not gateway_authorized:
            raise GatewayBypassError(
                f"Direct execution of protected tool '{tool_name}' outside TRACE gateway is forbidden.",
                tool_name=tool_name,
            )
        defn = self.require_registered(tool_name)
        executor = self._executors.get(tool_name)
        if executor is None:
            raise ValidationError(
                f"Tool '{tool_name}' has no bound backend executor.",
                details={"tool_name": tool_name},
            )

        async def _invoke() -> Any:
            if inspect.iscoroutinefunction(executor):
                return await executor(arguments)
            result = await asyncio.to_thread(executor, arguments)
            if inspect.isawaitable(result):
                return await result
            return result

        return await asyncio.wait_for(_invoke(), timeout=defn.timeout_seconds)
