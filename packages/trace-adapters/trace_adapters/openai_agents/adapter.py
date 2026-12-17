"""OpenAI Agents SDK adapter for TRACE."""

from __future__ import annotations

import json
from trace import ToolDefinition
from typing import Any

from trace_sdk.exceptions import ApprovalRequiredError, PolicyDeniedError

from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter, ToolSpec


class OpenAIAgentsTraceAdapter(BaseFrameworkAdapter):
    """Wraps OpenAI Agents SDK FunctionTool (`on_invoke_tool`) or `@function_tool` callables."""

    framework_name = "openai_agents"

    def coverage_report(self) -> AdapterCoverageReport:
        return AdapterCoverageReport(
            framework="openai_agents",
            adapter_name="OpenAIAgentsTraceAdapter",
            enforcement_boundary="OpenAI Agents SDK FunctionTool.on_invoke_tool / callable interception",
            limitations=[
                "Hosted OpenAI built-in tools executed inside OpenAI cloud infrastructure (e.g. hosted web search) "
                "cannot be intercepted locally unless routed through custom/MCP tools.",
            ],
            required_infrastructure_controls=[
                "Disable unmediated hosted tools with privileged side effects.",
                "Use TRACE-wrapped function tools or TRACE MCP Proxy for external actions.",
            ],
        )

    def wrap_tool(
        self,
        tool: Any,
        spec: ToolSpec | None = None,
        *,
        raise_on_denial: bool = False,
    ) -> Any:
        # Handle OpenAI Agents SDK FunctionTool-shaped objects (on_invoke_tool(ctx, args_json))
        if hasattr(tool, "on_invoke_tool") and callable(tool.on_invoke_tool):
            tool_name = getattr(tool, "name", "openai_tool")
            tool_desc = getattr(tool, "description", "")
            schema = getattr(tool, "params_json_schema", {"type": "object"})
            resolved_spec = spec or ToolSpec(
                tool_name=str(tool_name), description=str(tool_desc), input_schema=schema
            )
            original_invoke = tool.on_invoke_tool

            async def _raw_exec(args: dict[str, Any]) -> Any:
                return await original_invoke(None, json.dumps(args))

            self.client.register_tool(
                ToolDefinition(
                    tool_name=resolved_spec.tool_name,
                    description=resolved_spec.description,
                    category=resolved_spec.category,
                    default_operation=resolved_spec.operation,
                    default_sensitivity=resolved_spec.sensitivity,
                    input_schema=resolved_spec.input_schema,
                ),
                executor=_raw_exec,
            )

            async def _guarded_on_invoke(ctx: Any, args_json: str) -> Any:
                parsed = json.loads(args_json) if args_json else {}
                target = str(parsed.get(resolved_spec.resource_arg, parsed.get("target", "")))
                try:
                    return await self.client.invoke_tool(
                        tool_name=resolved_spec.tool_name,
                        operation=resolved_spec.operation,
                        arguments=parsed,
                        target_resource=target,
                        resource_sensitivity=resolved_spec.sensitivity,
                        framework=self.framework_name,
                    )
                except (PolicyDeniedError, ApprovalRequiredError) as exc:
                    if raise_on_denial:
                        raise
                    return json.dumps(
                        {
                            "trace_blocked": True,
                            "code": exc.code,
                            "reason": exc.message,
                            "decision_id": getattr(exc, "decision_id", ""),
                            "approval_id": getattr(exc, "approval_id", ""),
                        }
                    )

            tool.on_invoke_tool = _guarded_on_invoke
            return tool

        if callable(tool):
            resolved_spec = spec or ToolSpec(tool_name=getattr(tool, "__name__", "openai_tool"))
            return self.wrap_callable(tool, resolved_spec, raise_on_denial=raise_on_denial)

        raise TypeError(f"Unsupported OpenAI Agents tool type: {type(tool)}")
