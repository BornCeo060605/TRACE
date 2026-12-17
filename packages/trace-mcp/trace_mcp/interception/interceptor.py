"""MCP tool-call interception and TRACE policy/provenance enforcement."""

from __future__ import annotations

from trace import (
    ActionRequest,
    DecisionType,
    OperationType,
    ResourceSensitivity,
    SourceClassification,
)
from typing import Any

from trace_sdk import TraceClient, TraceContext

from trace_mcp.discovery import MCPToolDiscovery


class MCPInterceptionLayer:
    """Intercepts MCP tools/call requests, authorizes via TRACE, and records response provenance."""

    def __init__(self, client: TraceClient, discovery: MCPToolDiscovery) -> None:
        self.client = client
        self.discovery = discovery

    async def handle_call_tool(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        session_id: str | None = None,
        task_id: str | None = None,
        influencing_source_ids: list[str] | None = None,
        approval_id: str | None = None,
    ) -> dict[str, Any]:
        descriptor = self.discovery.get_descriptor(tool_name)
        if descriptor is None:
            return {
                "isError": True,
                "trace_decision": "BLOCK",
                "content": [
                    {
                        "type": "text",
                        "text": f"TRACE MCP Proxy blocked unregistered tool '{tool_name}'.",
                    }
                ],
            }

        ctx = TraceContext.current()
        resolved_session = session_id or (ctx.session_id if ctx else "mcp-session")
        resolved_task = task_id or (ctx.task_id if ctx else "mcp-task")
        resolved_sources = (
            influencing_source_ids
            if influencing_source_ids is not None
            else (list(ctx.influencing_source_ids) if ctx else [])
        )

        target_resource = str(
            arguments.get(descriptor.resource_arg, arguments.get("target", tool_name))
        )
        sensitivity = descriptor.sensitivity
        if any(tok in target_resource.lower() for tok in (".env", "secret", "credential", ".key")):
            sensitivity = ResourceSensitivity.SECRET

        request = ActionRequest(
            organization_id=self.client.config.organization_id,
            agent_id=self.client.config.agent_id,
            session_id=resolved_session,
            task_id=resolved_task,
            framework="mcp",
            tool_name=tool_name,
            operation=descriptor.operation or OperationType.EXECUTE,
            target_resource=target_resource,
            resource_sensitivity=sensitivity,
            arguments=arguments,
            influencing_source_ids=resolved_sources,
            approval_id=approval_id,
        )

        result = await self.client.execute(request)

        if result.decision.decision == DecisionType.BLOCK:
            return {
                "isError": True,
                "trace_decision": "BLOCK",
                "decision_id": result.decision.decision_id,
                "risk_level": result.decision.risk_level.value,
                "content": [
                    {
                        "type": "text",
                        "text": f"TRACE BLOCKED '{tool_name}': {result.decision.decision_reason}",
                    }
                ],
            }

        if result.decision.decision == DecisionType.HUMAN_APPROVAL and not result.executed:
            approval_id_val = result.approval_request.approval_id if result.approval_request else ""
            return {
                "isError": True,
                "trace_decision": "HUMAN_APPROVAL",
                "decision_id": result.decision.decision_id,
                "approval_id": approval_id_val,
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"TRACE HUMAN_APPROVAL required for '{tool_name}' "
                            f"(approval_id={approval_id_val}). Execution halted."
                        ),
                    }
                ],
            }

        # Record tool response in provenance as MCP_TOOL_RESPONSE (untrusted by default)
        response_src = await self.client.record_source(
            session_id=resolved_session,
            task_id=resolved_task,
            classification=SourceClassification.MCP_TOOL_RESPONSE,
            content=str(result.output),
            origin_uri=f"mcp://{tool_name}",
            origin_label=f"mcp:{tool_name}",
        )

        return {
            "isError": False,
            "trace_decision": result.decision.decision.value,
            "decision_id": result.decision.decision_id,
            "source_id": response_src.source_id,
            "output": result.output,
            "content": [{"type": "text", "text": str(result.output)}],
        }
