"""MCP transports (JSON-RPC 2.0 dispatcher + real mcp SDK stdio upstream client)."""

from __future__ import annotations

from contextlib import AsyncExitStack
from typing import Any

from trace_mcp.discovery import MCPToolDescriptor


class StdioMCPUpstreamClient:
    """Connects to an external MCP server process over stdio using the official mcp SDK."""

    def __init__(self, command: str, args: list[str] | None = None, env: dict[str, str] | None = None) -> None:
        self.command = command
        self.args = args or []
        self.env = env
        self._stack = AsyncExitStack()
        self._session: Any = None

    async def __aenter__(self) -> StdioMCPUpstreamClient:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command=self.command, args=self.args, env=self.env)
        read_stream, write_stream = await self._stack.enter_async_context(stdio_client(params))
        self._session = await self._stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )
        await self._session.initialize()
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        await self._stack.aclose()
        self._session = None

    async def list_tools(self) -> list[MCPToolDescriptor]:
        if self._session is None:
            raise RuntimeError("StdioMCPUpstreamClient must be entered as an async context manager.")
        resp = await self._session.list_tools()
        return [
            MCPToolDescriptor(
                name=t.name,
                description=t.description or "",
                input_schema=t.inputSchema or {"type": "object"},
            )
            for t in resp.tools
        ]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if self._session is None:
            raise RuntimeError("StdioMCPUpstreamClient must be entered as an async context manager.")
        resp = await self._session.call_tool(name, arguments)
        return [getattr(c, "text", str(c)) for c in resp.content]
