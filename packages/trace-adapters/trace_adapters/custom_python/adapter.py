"""Custom Python agent adapter for TRACE."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter, ToolSpec


class CustomPythonAdapter(BaseFrameworkAdapter):
    """Wraps arbitrary Python callables and toolkits with TRACE pre-execution enforcement."""

    framework_name = "custom_python"

    def coverage_report(self) -> AdapterCoverageReport:
        return AdapterCoverageReport(
            framework="custom_python",
            adapter_name="CustomPythonAdapter",
            enforcement_boundary="Python callable / decorator wrapper",
            limitations=[
                "Only functions wrapped via wrap_tool() or @protect_tool pass through TRACE.",
                "Direct module imports of underlying libraries are not blocked without OS/network isolation.",
            ],
            required_infrastructure_controls=[
                "Inject service credentials only inside TRACE Gateway or isolated worker process.",
            ],
        )

    def wrap_tool(
        self,
        tool: Any,
        spec: ToolSpec | None = None,
        *,
        raise_on_denial: bool = True,
    ) -> Callable[..., Any]:
        if not callable(tool):
            raise TypeError(f"CustomPythonAdapter expects a callable, got {type(tool)}")
        resolved_spec = spec or ToolSpec(tool_name=getattr(tool, "__name__", "custom_tool"))
        return self.wrap_callable(tool, resolved_spec, raise_on_denial=raise_on_denial)
