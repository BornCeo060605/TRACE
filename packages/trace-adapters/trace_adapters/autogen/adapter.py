"""Microsoft AutoGen adapter for TRACE."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from trace_sdk.exceptions import ApprovalRequiredError, PolicyDeniedError

from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter, ToolSpec


class AutoGenTraceAdapter(BaseFrameworkAdapter):
    """Wraps AutoGen tool callables / FunctionTool objects with TRACE pre-execution checks."""

    framework_name = "autogen"

    def coverage_report(self) -> AdapterCoverageReport:
        return AdapterCoverageReport(
            framework="autogen",
            adapter_name="AutoGenTraceAdapter",
            enforcement_boundary="AutoGen tool registration & function-call execution wrapper",
            limitations=[
                "Arbitrary code execution in AutoGen UserProxyAgent Docker/local code executors "
                "is outside tool-level wrapping unless routed through a protected execution tool.",
            ],
            required_infrastructure_controls=[
                "Disable unsandboxed code execution or enforce container egress policies.",
                "Provision sensitive infrastructure APIs only through TRACE Gateway.",
            ],
        )

    def wrap_tool(
        self,
        tool: Any,
        spec: ToolSpec | None = None,
        *,
        raise_on_denial: bool = False,
    ) -> Callable[..., Any]:
        """Wrap an AutoGen tool function or FunctionTool-like object."""
        if hasattr(tool, "func") and callable(tool.func):
            fn = tool.func
            default_name = getattr(tool, "name", fn.__name__)
            default_desc = getattr(tool, "description", fn.__doc__ or "")
        elif callable(tool):
            fn = tool
            default_name = getattr(tool, "__name__", "autogen_tool")
            default_desc = getattr(tool, "__doc__", "") or ""
        else:
            raise TypeError(f"Unsupported AutoGen tool type: {type(tool)}")

        resolved_spec = spec or ToolSpec(tool_name=str(default_name), description=str(default_desc))
        return self.wrap_callable(fn, resolved_spec, raise_on_denial=raise_on_denial)

    def create_executor_hook(self, specs: dict[str, ToolSpec]) -> Callable[[str, dict[str, Any]], Any]:
        """Create a central AutoGen tool-dispatch hook enforcing TRACE on every registered tool."""

        def _dispatch(tool_name: str, arguments: dict[str, Any]) -> Any:
            spec = specs.get(tool_name)
            if spec is None:
                return {"trace_blocked": True, "reason": f"Unregistered tool '{tool_name}'."}
            target = str(arguments.get(spec.resource_arg, arguments.get("target", "")))
            try:
                return self.client.invoke_tool_sync(
                    tool_name=spec.tool_name,
                    operation=spec.operation,
                    arguments=arguments,
                    target_resource=target,
                    resource_sensitivity=spec.sensitivity,
                    framework=self.framework_name,
                )
            except (PolicyDeniedError, ApprovalRequiredError) as exc:
                return {
                    "trace_blocked": True,
                    "code": exc.code,
                    "reason": exc.message,
                    "decision_id": getattr(exc, "decision_id", ""),
                    "approval_id": getattr(exc, "approval_id", ""),
                }

        return _dispatch

    def register_function(
        self,
        func: Callable[..., Any],
        spec: ToolSpec,
        *,
        caller: Any = None,
        executor: Any = None,
        raise_on_denial: bool = False,
    ) -> Callable[..., Any]:
        """Wrap and optionally register with AutoGen caller/executor agents if provided."""
        wrapped = self.wrap_tool(func, spec, raise_on_denial=raise_on_denial)
        if caller is not None and hasattr(caller, "register_for_llm"):
            caller.register_for_llm(name=spec.tool_name, description=spec.description)(wrapped)
        if executor is not None and hasattr(executor, "register_for_execution"):
            executor.register_for_execution(name=spec.tool_name)(wrapped)
        return wrapped
