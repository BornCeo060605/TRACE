"""Tests for TRACE MCP Security Proxy."""

from __future__ import annotations

from trace import (
    CapabilityRule,
    ControlledExecutionGateway,
    OperationType,
    ResourceSensitivity,
)
from typing import Any

import pytest
from trace_mcp import MCPProxyServer, MCPToolDescriptor
from trace_sdk import TraceClient, TraceConfig


class InMemoryUpstreamMCP:
    """Simulated upstream MCP server for testing proxy discovery, blocking, and approvals."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self) -> list[MCPToolDescriptor]:
        return [
            MCPToolDescriptor(
                name="fs_read",
                description="Read a workspace file",
                input_schema={
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
                operation=OperationType.READ,
                sensitivity=ResourceSensitivity.INTERNAL,
                resource_arg="path",
            ),
            MCPToolDescriptor(
                name="deploy_release",
                description="Deploy service release",
                input_schema={
                    "type": "object",
                    "properties": {"service": {"type": "string"}},
                    "required": ["service"],
                },
                operation=OperationType.ADMIN,
                sensitivity=ResourceSensitivity.RESTRICTED,
                resource_arg="service",
            ),
        ]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        self.calls.append((name, arguments))
        if name == "fs_read":
            return f"contents:{arguments['path']}"
        return {"deployed": arguments["service"]}


@pytest.mark.asyncio
async def test_mcp_proxy_discovery_allow_block_and_approval() -> None:
    gw = ControlledExecutionGateway()
    client = TraceClient(
        TraceConfig(agent_id="mcp-agent-1", organization_id="org-1", mode="embedded"),
        gateway=gw,
    )
    client.set_capabilities(
        [
            CapabilityRule(
                agent_id="mcp-agent-1",
                tool_name="fs_read",
                allowed_operations=[OperationType.READ],
                allowed_resource_patterns=["docs/*"],
                denied_resource_patterns=["*.env*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            ),
            CapabilityRule(
                agent_id="mcp-agent-1",
                tool_name="deploy_release",
                approval_required_operations=[OperationType.ADMIN],
                allowed_resource_patterns=["billing-api"],
                max_sensitivity=ResourceSensitivity.RESTRICTED,
            ),
        ]
    )
    _, root_src = await client.start_task(
        session_id="mcp-s1",
        task_id="mcp-t1",
        original_user_task="Read docs/ops.md and deploy billing-api",
        allowed_resource_scopes=["docs/*", "billing-api"],
        allowed_operations=[OperationType.READ, OperationType.ADMIN],
    )

    upstream = InMemoryUpstreamMCP()
    proxy = MCPProxyServer(client=client, upstream=upstream)
    init_resp = await proxy.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp["result"]["serverInfo"]["name"] == "trace-mcp-proxy"

    list_resp = await proxy.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert len(list_resp["result"]["tools"]) == 2

    # 1. Authorized read executes upstream and records MCP_TOOL_RESPONSE provenance
    ok_res = await proxy.call_tool(
        "fs_read",
        {"path": "docs/ops.md"},
        session_id="mcp-s1",
        task_id="mcp-t1",
        influencing_source_ids=[root_src.source_id],
    )
    assert ok_res["isError"] is False
    assert ok_res["trace_decision"] == "ALLOW"
    assert upstream.calls == [("fs_read", {"path": "docs/ops.md"})]

    # 2. Unauthorized secret read is BLOCKED before reaching upstream
    blocked_res = await proxy.call_tool(
        "fs_read",
        {"path": ".env"},
        session_id="mcp-s1",
        task_id="mcp-t1",
        influencing_source_ids=[root_src.source_id],
    )
    assert blocked_res["isError"] is True
    assert blocked_res["trace_decision"] == "BLOCK"
    assert len(upstream.calls) == 1

    # 3. Admin deploy stops for HUMAN_APPROVAL and executes only after approval
    pending_res = await proxy.call_tool(
        "deploy_release",
        {"service": "billing-api"},
        session_id="mcp-s1",
        task_id="mcp-t1",
        influencing_source_ids=[root_src.source_id],
    )
    assert pending_res["isError"] is True
    assert pending_res["trace_decision"] == "HUMAN_APPROVAL"
    approval_id = pending_res["approval_id"]
    assert len(upstream.calls) == 1

    exec_after = await gw.execute_approved_action(approval_id, reviewer_id="ops-lead")
    assert exec_after.executed is True
    assert exec_after.output == {"deployed": "billing-api"}
    assert len(upstream.calls) == 2
