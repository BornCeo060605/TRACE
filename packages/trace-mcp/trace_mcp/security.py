"""MCP Proxy security posture and honest enforcement coverage reporting."""

from __future__ import annotations

from pydantic import BaseModel, Field


class MCPCoverageReport(BaseModel):
    """Documents exact enforcement boundary of the TRACE MCP Proxy."""

    proxy_name: str = "TRACE MCP Security Proxy"
    covered_operations: list[str] = Field(
        default_factory=lambda: ["tools/list", "tools/call"]
    )
    uncovered_operations_note: str = (
        "TRACE MCP Proxy governs only tool discovery and tool calls routed through the proxy. "
        "Direct connections from an agent to an upstream MCP server, or non-proxied MCP resources/prompts, "
        "are NOT covered unless routed through this proxy and isolated at the network/transport layer."
    )
    recommended_controls: list[str] = Field(
        default_factory=lambda: [
            "Bind upstream MCP servers on localhost/internal network unreachable by the agent.",
            "Expose only the TRACE MCP Proxy endpoint/stdio wrapper to downstream agents.",
            "Treat all MCP tool responses as UNTRUSTED (MCP_TOOL_RESPONSE) in provenance lineage.",
        ]
    )
