"""Upstream MCP tool discovery and schema registration."""

from __future__ import annotations

from trace import OperationType, ResourceSensitivity, ToolDefinition
from typing import Any, Protocol

from pydantic import BaseModel, Field
from trace_sdk import TraceClient


class MCPToolDescriptor(BaseModel):
    """Normalized descriptor of a tool discovered from an upstream MCP server."""

    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})
    operation: OperationType = OperationType.EXECUTE
    sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL
    resource_arg: str = "path"


class UpstreamMCPTransport(Protocol):
    """Abstract upstream MCP server client supporting list_tools and call_tool."""

    async def list_tools(self) -> list[MCPToolDescriptor]: ...

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any: ...


class MCPToolDiscovery:
    """Discovers upstream MCP tools and registers them with TRACE Gateway."""

    def __init__(self, upstream: UpstreamMCPTransport, client: TraceClient) -> None:
        self.upstream = upstream
        self.client = client
        self._discovered: dict[str, MCPToolDescriptor] = {}

    async def discover_and_register(
        self,
        overrides: dict[str, tuple[OperationType, ResourceSensitivity, str]] | None = None,
    ) -> list[MCPToolDescriptor]:
        tools = await self.upstream.list_tools()
        override_map = overrides or {}
        registered: list[MCPToolDescriptor] = []

        for tool in tools:
            if tool.name in override_map:
                op, sens, res_arg = override_map[tool.name]
                tool = tool.model_copy(
                    update={"operation": op, "sensitivity": sens, "resource_arg": res_arg}
                )
            self._discovered[tool.name] = tool

            async def _upstream_executor(
                args: dict[str, Any], *, _name: str = tool.name
            ) -> Any:
                return await self.upstream.call_tool(_name, args)

            self.client.register_tool(
                ToolDefinition(
                    tool_name=tool.name,
                    description=tool.description,
                    category="mcp",
                    default_operation=tool.operation,
                    default_sensitivity=tool.sensitivity,
                    input_schema=tool.input_schema,
                ),
                executor=_upstream_executor,
            )
            registered.append(tool)
        return registered

    def get_descriptor(self, tool_name: str) -> MCPToolDescriptor | None:
        return self._discovered.get(tool_name)

    def list_discovered(self) -> list[MCPToolDescriptor]:
        return list(self._discovered.values())
