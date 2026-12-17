"""Common framework adapter contract and coverage reporting."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from trace import ActionRequest, OperationType, ResourceSensitivity
from typing import Any

from pydantic import BaseModel, Field
from trace_sdk import TraceClient, TraceContext


class AdapterCoverageReport(BaseModel):
    """Honest documentation of enforcement coverage and bypass limitations."""

    framework: str
    adapter_name: str
    supports_pre_tool_interception: bool = True
    supports_provenance_capture: bool = True
    supports_structured_denials: bool = True
    supports_human_approval_halt: bool = True
    enforcement_boundary: str
    limitations: list[str] = Field(default_factory=list)
    required_infrastructure_controls: list[str] = Field(default_factory=list)


class ToolSpec(BaseModel):
    """Normalized descriptor for wrapping a framework tool."""

    tool_name: str
    operation: OperationType = OperationType.EXECUTE
    sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL
    resource_arg: str = "path"
    category: str = "custom"
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})


class BaseFrameworkAdapter(ABC):
    """Base adapter translating framework tool calls into TRACE ActionRequests."""

    framework_name: str = "base"

    def __init__(self, client: TraceClient) -> None:
        self.client = client

    @abstractmethod
    def coverage_report(self) -> AdapterCoverageReport:
        """Return honest enforcement coverage and deployment boundary limitations."""

    def build_action_request(
        self,
        *,
        tool_name: str,
        operation: OperationType,
        arguments: dict[str, Any],
        target_resource: str = "",
        sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL,
        action_rationale: str = "",
        session_id: str | None = None,
        task_id: str | None = None,
        influencing_source_ids: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ActionRequest:
        ctx = TraceContext.current()
        return ActionRequest(
            organization_id=self.client.config.organization_id,
            agent_id=self.client.config.agent_id,
            session_id=session_id or (ctx.session_id if ctx else "default-session"),
            task_id=task_id or (ctx.task_id if ctx else "default-task"),
            framework=self.framework_name,
            tool_name=tool_name,
            operation=operation,
            target_resource=target_resource,
            resource_sensitivity=sensitivity,
            arguments=arguments,
            influencing_source_ids=(
                influencing_source_ids
                if influencing_source_ids is not None
                else (list(ctx.influencing_source_ids) if ctx else [])
            ),
            action_rationale=action_rationale,
            metadata=metadata or {},
        )

    @abstractmethod
    def wrap_tool(self, tool: Any, spec: ToolSpec) -> Any:
        """Wrap a framework-specific tool so every call routes through TRACE Core."""

    def wrap_callable(
        self,
        func: Callable[..., Any],
        spec: ToolSpec,
        *,
        raise_on_denial: bool = True,
    ) -> Callable[..., Any]:
        """Wrap a plain Python callable with TRACE gateway enforcement."""
        from trace import ToolDefinition

        from trace_sdk.exceptions import ApprovalRequiredError, PolicyDeniedError

        self.client.register_tool(
            ToolDefinition(
                tool_name=spec.tool_name,
                description=spec.description or (func.__doc__ or ""),
                category=spec.category,
                default_operation=spec.operation,
                default_sensitivity=spec.sensitivity,
                input_schema=spec.input_schema,
            ),
            executor=lambda args: func(**args),
        )

        def _wrapped(**kwargs: Any) -> Any:
            target = str(kwargs.get(spec.resource_arg, kwargs.get("target", "")))
            try:
                return self.client.invoke_tool_sync(
                    tool_name=spec.tool_name,
                    operation=spec.operation,
                    arguments=kwargs,
                    target_resource=target,
                    resource_sensitivity=spec.sensitivity,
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
                    "details": exc.details,
                }

        _wrapped.__name__ = spec.tool_name
        _wrapped.__doc__ = spec.description or func.__doc__
        return _wrapped
