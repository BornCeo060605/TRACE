"""Google Agent Development Kit (ADK) extensible adapter for TRACE."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from trace import OperationType, ResourceSensitivity, ToolDefinition
from typing import Any

from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter, ToolSpec


class GoogleADKTraceAdapter(BaseFrameworkAdapter):
    """Implements Google ADK `before_tool_callback` and tool wrapping integration."""

    framework_name = "google_adk"

    def coverage_report(self) -> AdapterCoverageReport:
        return AdapterCoverageReport(
            framework="google_adk",
            adapter_name="GoogleADKTraceAdapter",
            enforcement_boundary="Google ADK before_tool_callback & FunctionTool wrapper",
            limitations=[
                "before_tool_callback enforces authorization before tool execution within ADK Runner.",
                "Built-in server-side grounding tools require separate gateway/proxy controls.",
            ],
            required_infrastructure_controls=[
                "Attach before_tool_callback to every ADK LlmAgent.",
                "Keep privileged API tokens out of agent tool code; issue them only in TRACE Gateway.",
            ],
        )

    def wrap_tool(
        self,
        tool: Any,
        spec: ToolSpec | None = None,
        *,
        raise_on_denial: bool = False,
    ) -> Callable[..., Any]:
        if not callable(tool):
            raise TypeError(f"GoogleADKTraceAdapter expects a callable tool, got {type(tool)}")
        resolved_spec = spec or ToolSpec(tool_name=getattr(tool, "__name__", "adk_tool"))
        return self.wrap_callable(tool, resolved_spec, raise_on_denial=raise_on_denial)

    def build_before_tool_callback(
        self, tool_specs: dict[str, ToolSpec]
    ) -> Callable[[Any, dict[str, Any], Any], Awaitable[dict[str, Any] | None]]:
        """Return a callback matching Google ADK's before_tool_callback(tool, args, tool_context) contract.

        Returning a dict short-circuits tool execution in ADK with that response;
        returning None allows the tool to proceed.
        """

        async def _before_tool_callback(
            tool: Any, args: dict[str, Any], tool_context: Any = None
        ) -> dict[str, Any] | None:
            tool_name = getattr(tool, "name", None) or getattr(tool, "__name__", str(tool))
            spec = tool_specs.get(
                tool_name,
                ToolSpec(
                    tool_name=tool_name,
                    operation=OperationType.EXECUTE,
                    sensitivity=ResourceSensitivity.INTERNAL,
                ),
            )
            target = str(args.get(spec.resource_arg, args.get("target", "")))
            req = self.build_action_request(
                tool_name=spec.tool_name,
                operation=spec.operation,
                arguments=args,
                target_resource=target,
                sensitivity=spec.sensitivity,
                metadata={"adk_context": bool(tool_context)},
            )
            # Ensure tool definition exists for schema validation
            if self.client._gateway is not None and not self.client.gateway.tools.get_definition(spec.tool_name):
                self.client.register_tool(
                    ToolDefinition(
                        tool_name=spec.tool_name,
                        default_operation=spec.operation,
                        default_sensitivity=spec.sensitivity,
                        input_schema=spec.input_schema,
                    )
                )
            try:
                decision = await self.client.authorize(req)
            except Exception as exc:
                return {"trace_blocked": True, "reason": f"Fail-closed gateway error: {exc}"}

            if decision.decision.value == "BLOCK":
                return {
                    "trace_blocked": True,
                    "decision": "BLOCK",
                    "decision_id": decision.decision_id,
                    "reason": decision.decision_reason,
                }
            if decision.decision.value == "HUMAN_APPROVAL":
                # Create approval record via gateway execute path (without running tool)
                return {
                    "trace_blocked": True,
                    "decision": "HUMAN_APPROVAL",
                    "decision_id": decision.decision_id,
                    "reason": decision.decision_reason,
                }
            return None

        return _before_tool_callback
