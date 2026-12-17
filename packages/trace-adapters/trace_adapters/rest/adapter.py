"""REST-based external agent adapter for TRACE."""

from __future__ import annotations

from trace import ActionRequest, ExecutionResult, OperationType, ResourceSensitivity
from typing import Any

from pydantic import BaseModel, Field

from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter, ToolSpec


class RestToolCallPayload(BaseModel):
    """External language-agnostic REST payload submitted by non-Python agents."""

    session_id: str
    task_id: str
    tool_name: str
    operation: OperationType = OperationType.EXECUTE
    target_resource: str = ""
    resource_sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL
    arguments: dict[str, Any] = Field(default_factory=dict)
    influencing_source_ids: list[str] = Field(default_factory=list)
    action_rationale: str = ""
    approval_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RestAgentAdapter(BaseFrameworkAdapter):
    """Translates external REST tool invocation payloads into TRACE ActionRequests."""

    framework_name = "rest"

    def coverage_report(self) -> AdapterCoverageReport:
        return AdapterCoverageReport(
            framework="rest",
            adapter_name="RestAgentAdapter",
            enforcement_boundary="HTTP/REST Gateway API boundary",
            limitations=[
                "Coverage applies to tools invoked via TRACE REST /authorize or /gateway/execute.",
                "External agents calling third-party APIs directly bypass TRACE unless blocked by network egress rules.",
            ],
            required_infrastructure_controls=[
                "Require mTLS/HMAC-signed requests between external agent runtime and TRACE Gateway.",
                "Deny direct internet/service egress from agent containers; permit only TRACE Gateway egress.",
            ],
        )

    def wrap_tool(self, tool: Any, spec: ToolSpec | None = None) -> Any:
        if callable(tool):
            resolved_spec = spec or ToolSpec(tool_name=getattr(tool, "__name__", "rest_tool"))
            return self.wrap_callable(tool, resolved_spec, raise_on_denial=False)
        raise TypeError("RestAgentAdapter.wrap_tool expects a callable or use handle_rest_request().")

    def to_action_request(self, payload: RestToolCallPayload) -> ActionRequest:
        return self.build_action_request(
            tool_name=payload.tool_name,
            operation=payload.operation,
            arguments=payload.arguments,
            target_resource=payload.target_resource,
            sensitivity=payload.resource_sensitivity,
            action_rationale=payload.action_rationale,
            session_id=payload.session_id,
            task_id=payload.task_id,
            influencing_source_ids=payload.influencing_source_ids,
            metadata=payload.metadata,
        )

    async def handle_rest_request(self, payload: RestToolCallPayload) -> ExecutionResult:
        req = self.to_action_request(payload)
        req.approval_id = payload.approval_id
        return await self.client.execute(req)
