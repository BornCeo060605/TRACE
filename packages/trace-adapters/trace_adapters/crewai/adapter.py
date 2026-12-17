"""CrewAI adapter for TRACE."""

from __future__ import annotations

from trace import ToolDefinition
from typing import Any

from trace_sdk.exceptions import ApprovalRequiredError, PolicyDeniedError

from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter, ToolSpec


class _ProtectedCrewAIToolProxy:
    """Proxy compatible with CrewAI BaseTool (`name`, `description`, `run`, `_run`)."""

    def __init__(
        self,
        adapter: CrewAITraceAdapter,
        original_tool: Any,
        spec: ToolSpec,
        raise_on_denial: bool = False,
    ) -> None:
        self._adapter = adapter
        self._original_tool = original_tool
        self._spec = spec
        self._raise_on_denial = raise_on_denial
        self.name = spec.tool_name
        self.description = spec.description

    def _run(self, **kwargs: Any) -> Any:
        target = str(kwargs.get(self._spec.resource_arg, kwargs.get("target", "")))
        try:
            return self._adapter.client.invoke_tool_sync(
                tool_name=self._spec.tool_name,
                operation=self._spec.operation,
                arguments=kwargs,
                target_resource=target,
                resource_sensitivity=self._spec.sensitivity,
                framework=self._adapter.framework_name,
            )
        except (PolicyDeniedError, ApprovalRequiredError) as exc:
            if self._raise_on_denial:
                raise
            return {
                "trace_blocked": True,
                "code": exc.code,
                "reason": exc.message,
                "decision_id": getattr(exc, "decision_id", ""),
                "approval_id": getattr(exc, "approval_id", ""),
            }

    def run(self, *args: Any, **kwargs: Any) -> Any:
        if args and not kwargs and isinstance(args[0], dict):
            kwargs = args[0]
        return self._run(**kwargs)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.run(*args, **kwargs)


class CrewAITraceAdapter(BaseFrameworkAdapter):
    """Wraps CrewAI BaseTool instances or task tool callables."""

    framework_name = "crewai"

    def coverage_report(self) -> AdapterCoverageReport:
        return AdapterCoverageReport(
            framework="crewai",
            adapter_name="CrewAITraceAdapter",
            enforcement_boundary="CrewAI BaseTool.run / _run interception proxy",
            limitations=[
                "Only tools wrapped with CrewAITraceAdapter.wrap_tool() are intercepted.",
                "Crew memory/delegation internal LLM messages are only traced if recorded as provenance sources.",
            ],
            required_infrastructure_controls=[
                "Isolate payment/DB/external service credentials behind TRACE Gateway.",
            ],
        )

    def wrap_tool(
        self,
        tool: Any,
        spec: ToolSpec | None = None,
        *,
        raise_on_denial: bool = False,
    ) -> Any:
        tool_name = getattr(tool, "name", None) or getattr(tool, "__name__", "crewai_tool")
        tool_desc = getattr(tool, "description", None) or (getattr(tool, "__doc__", "") or "")
        resolved_spec = spec or ToolSpec(tool_name=str(tool_name), description=str(tool_desc))

        if hasattr(tool, "_run") and callable(tool._run):
            def raw_exec(args: dict[str, Any]) -> Any:
                return tool._run(**args)
        elif hasattr(tool, "run") and callable(tool.run):
            def raw_exec(args: dict[str, Any]) -> Any:
                return tool.run(**args)
        elif callable(tool):
            def raw_exec(args: dict[str, Any]) -> Any:
                return tool(**args)
        else:
            raise TypeError(f"Unsupported CrewAI tool object: {type(tool)}")

        self.client.register_tool(
            ToolDefinition(
                tool_name=resolved_spec.tool_name,
                description=resolved_spec.description,
                category=resolved_spec.category,
                default_operation=resolved_spec.operation,
                default_sensitivity=resolved_spec.sensitivity,
                input_schema=resolved_spec.input_schema,
            ),
            executor=raw_exec,
        )
        return _ProtectedCrewAIToolProxy(
            self, tool, resolved_spec, raise_on_denial=raise_on_denial
        )
