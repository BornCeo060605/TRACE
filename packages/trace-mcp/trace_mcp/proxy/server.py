"""TRACE MCP Security Proxy Server."""

from __future__ import annotations

from trace import OperationType, ResourceSensitivity
from typing import Any

from trace_sdk import TraceClient

from trace_mcp.discovery import (
    MCPToolDescriptor,
    MCPToolDiscovery,
    UpstreamMCPTransport,
)
from trace_mcp.interception import MCPInterceptionLayer
from trace_mcp.security import MCPCoverageReport


class MCPProxyServer:
    """Exposes upstream MCP tools to downstream agents strictly through TRACE."""

    def __init__(self, client: TraceClient, upstream: UpstreamMCPTransport) -> None:
        self.client = client
        self.discovery = MCPToolDiscovery(upstream=upstream, client=client)
        self.interceptor = MCPInterceptionLayer(client=client, discovery=self.discovery)
        self._initialized = False

    async def initialize(
        self,
        overrides: dict[str, tuple[OperationType, ResourceSensitivity, str]] | None = None,
    ) -> list[MCPToolDescriptor]:
        tools = await self.discovery.discover_and_register(overrides=overrides)
        self._initialized = True
        return tools

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "inputSchema": t.input_schema,
            }
            for t in self.discovery.list_discovered()
        ]

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        session_id: str | None = None,
        task_id: str | None = None,
        influencing_source_ids: list[str] | None = None,
        approval_id: str | None = None,
    ) -> dict[str, Any]:
        return await self.interceptor.handle_call_tool(
            tool_name=name,
            arguments=arguments,
            session_id=session_id,
            task_id=task_id,
            influencing_source_ids=influencing_source_ids,
            approval_id=approval_id,
        )

    async def handle_jsonrpc(self, message: dict[str, Any]) -> dict[str, Any]:
        """Handle a JSON-RPC 2.0 MCP message (`initialize`, `tools/list`, `tools/call`)."""
        msg_id = message.get("id")
        method = message.get("method", "")
        params = message.get("params") or {}

        if method == "initialize":
            if not self._initialized:
                await self.initialize()
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "trace-mcp-proxy", "version": "0.1.0"},
                    "capabilities": {"tools": {"listChanged": False}},
                },
            }

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"tools": self.list_tools()},
            }

        if method == "tools/call":
            result = await self.call_tool(
                name=params.get("name", ""),
                arguments=params.get("arguments") or {},
                session_id=params.get("_meta", {}).get("session_id"),
                task_id=params.get("_meta", {}).get("task_id"),
                approval_id=params.get("_meta", {}).get("approval_id"),
            )
            return {"jsonrpc": "2.0", "id": msg_id, "result": result}

        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method '{method}' not supported by TRACE MCP Proxy."},
        }

    def coverage_report(self) -> MCPCoverageReport:
        return MCPCoverageReport()
