"""TRACE Python SDK Client supporting embedded TRACE Core and remote SaaS API modes."""

from __future__ import annotations

import asyncio
import json
from trace import (
    ActionRequest,
    CapabilityRule,
    ControlledExecutionGateway,
    DecisionType,
    ExecutionResult,
    IntentAnchor,
    OperationType,
    ResourceSensitivity,
    SecurityDecision,
    SecurityPolicy,
    SourceClassification,
    SourceRecord,
    ToolDefinition,
)
from trace.models.tool import ToolCallable
from typing import Any

import httpx

from trace_sdk.authentication import AgentCredentialAuth
from trace_sdk.config import TraceConfig
from trace_sdk.context import TraceContext
from trace_sdk.exceptions import ApprovalRequiredError, PolicyDeniedError, RemoteGatewayError


class TraceClient:
    """Primary SDK interface for integrating AI agents with TRACE."""

    def __init__(
        self,
        config: TraceConfig,
        *,
        gateway: ControlledExecutionGateway | None = None,
    ) -> None:
        self.config = config
        self.auth = AgentCredentialAuth(config.agent_id, config.api_key)
        self._gateway = gateway or (
            ControlledExecutionGateway(fail_closed=config.fail_closed)
            if config.mode == "embedded"
            else None
        )
        self._local_executors: dict[str, ToolCallable] = {}

    @property
    def gateway(self) -> ControlledExecutionGateway:
        if self._gateway is None:
            raise RuntimeError("No embedded gateway configured when mode='remote'.")
        return self._gateway

    def register_tool(
        self,
        definition: ToolDefinition,
        executor: ToolCallable | None = None,
    ) -> None:
        """Register a protected tool executor locally or against the embedded gateway."""
        if executor is not None:
            self._local_executors[definition.tool_name] = executor
        if self._gateway is not None:
            self._gateway.tools.register(definition, executor=executor)

    def set_capabilities(self, rules: list[CapabilityRule]) -> None:
        """Configure capabilities in embedded mode."""
        if self._gateway is not None:
            self._gateway.capabilities.set_agent_capabilities(self.config.agent_id, rules)

    def assign_policy(self, policy: SecurityPolicy | str) -> None:
        """Assign a policy in embedded mode."""
        if self._gateway is not None:
            if isinstance(policy, str):
                self._gateway.policy.assign_policy(self.config.agent_id, policy)
            else:
                self._gateway.policy.register_policy(policy)
                self._gateway.policy.assign_policy(self.config.agent_id, policy.policy_id)

    async def start_task(
        self,
        *,
        session_id: str,
        task_id: str,
        original_user_task: str,
        authorized_objectives: list[str] | None = None,
        allowed_resource_scopes: list[str] | None = None,
        allowed_operations: list[OperationType] | None = None,
    ) -> tuple[IntentAnchor, SourceRecord]:
        """Establish a persistent IntentAnchor and root ORIGINAL_USER_TASK provenance record."""
        anchor = IntentAnchor(
            task_id=task_id,
            session_id=session_id,
            agent_id=self.config.agent_id,
            organization_id=self.config.organization_id,
            original_user_task=original_user_task,
            authorized_objectives=authorized_objectives or [],
            allowed_resource_scopes=allowed_resource_scopes or [],
            allowed_operations=allowed_operations or [],
        )
        if self._gateway is not None:
            self._gateway.intent.register_anchor(anchor)
            src = self._gateway.provenance.register_source(
                session_id=session_id,
                task_id=task_id,
                classification=SourceClassification.ORIGINAL_USER_TASK,
                content=original_user_task,
                origin_label="user_prompt",
            )
            TraceContext.add_source_id(src.source_id)
            return anchor, src

        payload = anchor.model_dump(mode="json")
        data = await self._post("/gateway/tasks", payload)
        src = SourceRecord.model_validate(data["source_record"])
        TraceContext.add_source_id(src.source_id)
        return IntentAnchor.model_validate(data["intent_anchor"]), src

    async def record_source(
        self,
        *,
        session_id: str,
        task_id: str,
        classification: SourceClassification,
        content: str,
        origin_uri: str = "",
        origin_label: str = "",
        parent_source_ids: list[str] | None = None,
    ) -> SourceRecord:
        """Record a retrieved or external source into TRACE Provenance Engine."""
        if self._gateway is not None:
            src = self._gateway.provenance.register_source(
                session_id=session_id,
                task_id=task_id,
                classification=classification,
                content=content,
                origin_uri=origin_uri,
                origin_label=origin_label,
                parent_source_ids=parent_source_ids,
            )
            TraceContext.add_source_id(src.source_id)
            return src

        payload = {
            "organization_id": self.config.organization_id,
            "agent_id": self.config.agent_id,
            "session_id": session_id,
            "task_id": task_id,
            "classification": classification.value,
            "content": content,
            "origin_uri": origin_uri,
            "origin_label": origin_label,
            "parent_source_ids": parent_source_ids or [],
        }
        data = await self._post("/gateway/sources", payload)
        src = SourceRecord.model_validate(data)
        TraceContext.add_source_id(src.source_id)
        return src

    async def authorize(self, request: ActionRequest) -> SecurityDecision:
        """Evaluate an ActionRequest without executing the tool."""
        if self._gateway is not None:
            return self._gateway.evaluate_only(request)
        data = await self._post("/authorize", request.model_dump(mode="json"))
        return SecurityDecision.model_validate(data)

    async def execute(self, request: ActionRequest) -> ExecutionResult:
        """Submit an ActionRequest through the TRACE Controlled Execution Gateway."""
        if self._gateway is not None:
            return await self._gateway.execute(request)

        # Remote mode: authorize on TRACE SaaS API first; if ALLOW and a local executor
        # is registered for client-side execution, execute only after verified ALLOW,
        # OR use server-side /gateway/execute when tool runs remotely.
        if request.tool_name in self._local_executors:
            decision = await self.authorize(request)
            if decision.decision == DecisionType.BLOCK:
                return ExecutionResult(
                    request_id=request.request_id,
                    decision=decision,
                    executed=False,
                    error=decision.decision_reason,
                )
            if decision.decision == DecisionType.HUMAN_APPROVAL:
                # Server-side gateway creates the approval record when /gateway/execute is called
                data = await self._post("/gateway/execute", request.model_dump(mode="json"))
                return ExecutionResult.model_validate(data)
            executor = self._local_executors[request.tool_name]
            output = await asyncio.to_thread(executor, request.arguments)
            return ExecutionResult(
                request_id=request.request_id,
                decision=decision,
                executed=True,
                output=output,
            )

        data = await self._post("/gateway/execute", request.model_dump(mode="json"))
        return ExecutionResult.model_validate(data)

    async def invoke_tool(
        self,
        *,
        tool_name: str,
        operation: OperationType,
        arguments: dict[str, Any],
        target_resource: str = "",
        resource_sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL,
        framework: str = "custom_python",
        action_rationale: str = "",
        session_id: str | None = None,
        task_id: str | None = None,
        influencing_source_ids: list[str] | None = None,
        approval_id: str | None = None,
    ) -> Any:
        """High-level wrapper that builds ActionRequest from active TraceContext and executes or raises."""
        ctx = TraceContext.current()
        resolved_session = session_id or (ctx.session_id if ctx else "default-session")
        resolved_task = task_id or (ctx.task_id if ctx else "default-task")
        resolved_sources = (
            influencing_source_ids
            if influencing_source_ids is not None
            else (list(ctx.influencing_source_ids) if ctx else [])
        )

        request = ActionRequest(
            organization_id=self.config.organization_id,
            agent_id=self.config.agent_id,
            session_id=resolved_session,
            task_id=resolved_task,
            framework=framework,
            tool_name=tool_name,
            operation=operation,
            target_resource=target_resource,
            resource_sensitivity=resource_sensitivity,
            arguments=arguments,
            influencing_source_ids=resolved_sources,
            action_rationale=action_rationale,
            approval_id=approval_id,
        )
        result = await self.execute(request)
        if result.decision.decision == DecisionType.BLOCK:
            raise PolicyDeniedError(
                result.decision.decision_reason,
                decision_id=result.decision.decision_id,
                policy_id=result.decision.policy_id,
                risk_level=result.decision.risk_level.value,
            )
        if result.decision.decision == DecisionType.HUMAN_APPROVAL and not result.executed:
            approval_id_val = result.approval_request.approval_id if result.approval_request else ""
            action_hash_val = result.approval_request.action_hash if result.approval_request else ""
            raise ApprovalRequiredError(
                result.error or "Human approval required.",
                approval_id=approval_id_val,
                decision_id=result.decision.decision_id,
                action_hash=action_hash_val,
            )
        return result.output

    def invoke_tool_sync(self, **kwargs: Any) -> Any:
        """Synchronous helper for frameworks/agents running inside sync threads."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.invoke_tool(**kwargs))
        # If already inside an event loop, run in a dedicated thread preserving ContextVars
        import concurrent.futures
        import contextvars

        ctx = contextvars.copy_context()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(ctx.run, lambda: asyncio.run(self.invoke_tool(**kwargs))).result()

    async def verify_connection(self) -> dict[str, Any]:
        """Verify agent connectivity, credentials, and gateway reachability."""
        if self._gateway is not None:
            return {
                "status": "verified",
                "mode": "embedded",
                "agent_id": self.config.agent_id,
                "registered_tools": [t.tool_name for t in self._gateway.tools.list_tools()],
            }
        return await self._post(f"/onboarding/{self.config.agent_id}/verify", {})

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.config.base_url.rstrip('/')}{path}"
        body = json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            **self.auth.build_headers(body),
        }
        try:
            async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
                resp = await client.post(url, content=body, headers=headers)
                resp.raise_for_status()
                return resp.json()  # type: ignore[no-any-return]
        except Exception as exc:
            if self.config.fail_closed:
                raise RemoteGatewayError(
                    f"Fail-closed: unable to reach TRACE gateway at {url}: {exc}"
                ) from exc
            raise
