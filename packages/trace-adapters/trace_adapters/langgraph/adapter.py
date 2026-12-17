"""LangGraph / LangChain adapter for TRACE."""

from __future__ import annotations

from collections.abc import Callable
from trace import ToolDefinition
from typing import Any

from trace_sdk.exceptions import ApprovalRequiredError, PolicyDeniedError

from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter, ToolSpec


class LangGraphTraceAdapter(BaseFrameworkAdapter):
    """Wraps LangChain BaseTool / StructuredTool objects or callables for LangGraph agents."""

    framework_name = "langgraph"

    def coverage_report(self) -> AdapterCoverageReport:
        return AdapterCoverageReport(
            framework="langgraph",
            adapter_name="LangGraphTraceAdapter",
            enforcement_boundary="LangChain BaseTool / ToolNode pre-invocation wrapper",
            limitations=[
                "In-process Python wrappers only govern tools wrapped via wrap_tool().",
                "Unwrapped tools or raw Python imports inside custom graph nodes bypass TRACE.",
            ],
            required_infrastructure_controls=[
                "Remove direct API credentials from agent runtime environment.",
                "Route external network/tool access through TRACE Gateway or network egress proxy.",
            ],
        )

    def wrap_tool(
        self,
        tool: Any,
        spec: ToolSpec | None = None,
        *,
        raise_on_denial: bool = False,
    ) -> Any:
        """Wrap a LangChain BaseTool (or callable) into a TRACE-governed LangChain StructuredTool."""
        try:
            from langchain_core.tools import BaseTool, StructuredTool
        except ImportError as exc:
            raise ImportError(
                "langchain-core is required for LangGraphTraceAdapter.wrap_tool(). "
                "Install with: pip install 'trace-adapters[langgraph]'"
            ) from exc

        if isinstance(tool, BaseTool):
            raw_schema = getattr(tool, "args_schema", None)
            if isinstance(raw_schema, dict):
                inferred_schema = raw_schema
            elif raw_schema is not None and hasattr(raw_schema, "model_json_schema"):
                inferred_schema = raw_schema.model_json_schema()
            else:
                inferred_schema = {"type": "object"}
            resolved_spec = spec or ToolSpec(
                tool_name=tool.name,
                description=tool.description,
                input_schema=inferred_schema,
            )
            args_schema = getattr(tool, "args_schema", None)

            def _raw_executor(args: dict[str, Any]) -> Any:
                return tool.invoke(args)

            def _governed_sync(**kwargs: Any) -> Any:
                target = str(kwargs.get(resolved_spec.resource_arg, kwargs.get("target", "")))
                try:
                    return self.client.invoke_tool_sync(
                        tool_name=resolved_spec.tool_name,
                        operation=resolved_spec.operation,
                        arguments=kwargs,
                        target_resource=target,
                        resource_sensitivity=resolved_spec.sensitivity,
                        framework=self.framework_name,
                    )
                except (PolicyDeniedError, ApprovalRequiredError) as exc:
                    if raise_on_denial:
                        raise
                    return {
                        "trace_blocked": True,
                        "code": exc.code,
                        "reason": exc.message,
                        "decision_id": getattr(exc, "decision_id", ""),
                        "approval_id": getattr(exc, "approval_id", ""),
                    }

            self.client.register_tool(
                ToolDefinition(
                    tool_name=resolved_spec.tool_name,
                    description=resolved_spec.description,
                    category=resolved_spec.category,
                    default_operation=resolved_spec.operation,
                    default_sensitivity=resolved_spec.sensitivity,
                    input_schema=resolved_spec.input_schema,
                ),
                executor=_raw_executor,
            )

            return StructuredTool.from_function(
                func=_governed_sync,
                name=resolved_spec.tool_name,
                description=resolved_spec.description or f"TRACE-protected {resolved_spec.tool_name}",
                args_schema=args_schema,
            )

        if callable(tool):
            resolved_spec = spec or ToolSpec(tool_name=getattr(tool, "__name__", "custom_tool"))
            wrapped_fn: Callable[..., Any] = self.wrap_callable(
                tool, resolved_spec, raise_on_denial=raise_on_denial
            )
            return StructuredTool.from_function(
                func=wrapped_fn,
                name=resolved_spec.tool_name,
                description=resolved_spec.description or (tool.__doc__ or resolved_spec.tool_name),
            )

        raise TypeError(f"Unsupported tool type for LangGraphTraceAdapter: {type(tool)}")
