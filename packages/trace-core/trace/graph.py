"""LangGraph Security StateGraph orchestrating TRACE Triad & Controlled Execution.

Nodes:
    1. validate_request
    2. resolve_provenance
    3. verify_intent
    4. check_capabilities
    5. assess_risk
    6. evaluate_policy
    7. route_decision (conditional edge -> ALLOW / HUMAN_APPROVAL / BLOCK)
    8. execute_authorized_tool / create_approval_request / reject_action
    9. persist_audit
    10. return_result
"""

from __future__ import annotations

import time
from trace.contracts.actions import (
    ActionRequest,
    ApprovalRequestRecord,
    AuthorityAssessment,
    CapabilityRule,
    ExecutionResult,
    IntentAnchor,
    IntentAssessment,
    SecurityDecision,
    SecurityPolicy,
    compute_action_hash,
)
from trace.contracts.enums import DecisionType, RiskLevel
from trace.contracts.provenance import SourceEvidence
from trace.exceptions import AuthenticationError, GatewayUnavailableError, ValidationError
from typing import TYPE_CHECKING, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

if TYPE_CHECKING:
    from trace.gateway.gateway import ControlledExecutionGateway


class SecurityGraphState(TypedDict, total=False):
    """Typed state passed across the TRACE LangGraph security pipeline."""

    request: ActionRequest
    intent_anchor: IntentAnchor | None
    capability_rules: list[CapabilityRule] | None
    policy: SecurityPolicy | None
    started_at: float

    source_evidence: SourceEvidence
    intent_assessment: IntentAssessment
    authority_assessment: AuthorityAssessment
    risk_score: int
    risk_level: RiskLevel
    decision: SecurityDecision

    approval_record: ApprovalRequestRecord | None
    raw_output: Any
    safe_output: Any
    response_tainted: bool
    response_injection_signals: list[str]
    executed: bool
    error: str | None
    audit_event_type: str
    audit_payload: dict[str, Any]
    result: ExecutionResult
    graph_trace: list[str]


class TraceSecurityGraph:
    """Compiled LangGraph StateGraph executing deterministic TRACE security nodes."""

    def __init__(self, gateway: ControlledExecutionGateway) -> None:
        self._gw = gateway
        self._app = self._compile()

    def _compile(self) -> Any:
        builder: StateGraph[SecurityGraphState] = StateGraph(SecurityGraphState)
        builder.add_node("validate_request", self._validate_request)
        builder.add_node("resolve_provenance", self._resolve_provenance)
        builder.add_node("verify_intent", self._verify_intent)
        builder.add_node("check_capabilities", self._check_capabilities)
        builder.add_node("assess_risk", self._assess_risk)
        builder.add_node("evaluate_policy", self._evaluate_policy)
        builder.add_node("execute_authorized_tool", self._execute_authorized_tool)
        builder.add_node("create_approval_request", self._create_approval_request)
        builder.add_node("reject_action", self._reject_action)
        builder.add_node("persist_audit", self._persist_audit)
        builder.add_node("return_result", self._return_result)

        builder.add_edge(START, "validate_request")
        builder.add_edge("validate_request", "resolve_provenance")
        builder.add_edge("resolve_provenance", "verify_intent")
        builder.add_edge("verify_intent", "check_capabilities")
        builder.add_edge("check_capabilities", "assess_risk")
        builder.add_edge("assess_risk", "evaluate_policy")
        builder.add_conditional_edges(
            "evaluate_policy",
            self._route_decision,
            {
                "execute": "execute_authorized_tool",
                "approve": "create_approval_request",
                "block": "reject_action",
            },
        )
        builder.add_edge("execute_authorized_tool", "persist_audit")
        builder.add_edge("create_approval_request", "persist_audit")
        builder.add_edge("reject_action", "persist_audit")
        builder.add_edge("persist_audit", "return_result")
        builder.add_edge("return_result", END)
        return builder.compile()

    def _append_trace(self, state: SecurityGraphState, node_name: str) -> list[str]:
        return [*state.get("graph_trace", []), node_name]

    def _validate_request(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        if self._gw._authenticator is not None and not self._gw._authenticator(req):
            raise AuthenticationError(
                f"Authentication failed for agent '{req.agent_id}'.",
                details={"agent_id": req.agent_id, "session_id": req.session_id},
            )
        tool_def = self._gw.tools.require_registered(req.tool_name)
        tool_def.validate_arguments(req.arguments)
        return {"graph_trace": self._append_trace(state, "validate_request")}

    def _resolve_provenance(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        evidence = self._gw.provenance.evaluate_sources(
            task_id=req.task_id,
            influencing_source_ids=req.influencing_source_ids,
            action_rationale=req.action_rationale,
        )
        return {
            "source_evidence": evidence,
            "graph_trace": self._append_trace(state, "resolve_provenance"),
        }

    def _verify_intent(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        anchor = state.get("intent_anchor") or self._gw.intent.get_anchor(req.task_id)
        assessment = self._gw.intent.evaluate(req, anchor=anchor)
        return {
            "intent_assessment": assessment,
            "graph_trace": self._append_trace(state, "verify_intent"),
        }

    def _check_capabilities(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        assessment = self._gw.capabilities.evaluate(req, rules=state.get("capability_rules"))
        return {
            "authority_assessment": assessment,
            "graph_trace": self._append_trace(state, "check_capabilities"),
        }

    def _assess_risk(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        score, level = self._gw.risk.evaluate(
            req,
            state["source_evidence"],
            state["intent_assessment"],
            state["authority_assessment"],
        )
        return {
            "risk_score": score,
            "risk_level": level,
            "graph_trace": self._append_trace(state, "assess_risk"),
        }

    def _evaluate_policy(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        source_ev = state["source_evidence"]
        intent_ev = state["intent_assessment"]
        auth_ev = state["authority_assessment"]
        risk_level = state["risk_level"]
        risk_score = state["risk_score"]

        decision_type, active_policy, matched_rules, reason = self._gw.policy.evaluate(
            req,
            source_ev,
            intent_ev,
            auth_ev,
            risk_level,
            policy=state.get("policy"),
        )
        action_hash = compute_action_hash(
            agent_id=req.agent_id,
            task_id=req.task_id,
            tool_name=req.tool_name,
            operation=req.operation.value,
            target_resource=req.target_resource,
            arguments=req.arguments,
            policy_version=active_policy.version,
        )
        decision = SecurityDecision(
            request_id=req.request_id,
            organization_id=req.organization_id,
            agent_id=req.agent_id,
            session_id=req.session_id,
            task_id=req.task_id,
            tool_name=req.tool_name,
            requested_operation=req.operation,
            target_resource=req.target_resource,
            decision=decision_type,
            risk_level=risk_level,
            risk_score=risk_score,
            source_evidence=source_ev,
            intent_assessment=intent_ev,
            authority_assessment=auth_ev,
            policy_id=active_policy.policy_id,
            policy_version=active_policy.version,
            matched_policy_rules=matched_rules,
            decision_reason=reason,
            requires_approval=(decision_type == DecisionType.HUMAN_APPROVAL),
            action_hash=action_hash,
        )
        self._gw._decisions[decision.decision_id] = decision
        self._gw.provenance.record_action_influence(
            session_id=req.session_id,
            task_id=req.task_id,
            source_ids=source_ev.lineage_chain,
            action_id=decision.decision_id,
        )
        return {
            "decision": decision,
            "graph_trace": self._append_trace(state, "evaluate_policy"),
        }

    def _route_decision(
        self, state: SecurityGraphState
    ) -> Literal["execute", "approve", "block"]:
        decision = state["decision"]
        req = state["request"]
        if decision.decision == DecisionType.BLOCK:
            return "block"
        if decision.decision == DecisionType.HUMAN_APPROVAL and not req.approval_id:
            return "approve"
        return "execute"

    async def _execute_authorized_tool(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        decision = state["decision"]
        approval_record: ApprovalRequestRecord | None = None
        if decision.decision == DecisionType.HUMAN_APPROVAL and req.approval_id:
            approval_record = self._gw.approvals.verify_for_execution(
                req.approval_id,
                req,
                policy_version=decision.policy_version,
            )
            decision.approval_id = approval_record.approval_id

        raw_output = await self._gw.tools.execute_verified(
            req.tool_name,
            req.arguments,
            gateway_authorized=True,
        )
        safe_output, response_tainted, response_signals = self._gw.inspect_tool_response(
            req, decision, raw_output
        )
        if approval_record is not None:
            self._gw.approvals.mark_executed(approval_record.approval_id)

        return {
            "executed": True,
            "approval_record": approval_record,
            "raw_output": raw_output,
            "safe_output": safe_output,
            "response_tainted": response_tainted,
            "response_injection_signals": response_signals,
            "error": None,
            "audit_event_type": "TOOL_EXECUTION_ALLOWED",
            "audit_payload": {
                "operation": req.operation.value,
                "target_resource": req.target_resource,
                "arguments": req.arguments,
                "approval_id": decision.approval_id,
                "response_tainted": response_tainted,
                "response_injection_signals": response_signals,
                "output_preview": str(safe_output)[:400],
            },
            "graph_trace": self._append_trace(state, "execute_authorized_tool"),
        }

    def _create_approval_request(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        decision = state["decision"]
        anchor = state.get("intent_anchor") or self._gw.intent.get_anchor(req.task_id)
        original_task = anchor.original_user_task if anchor else "Unknown task"
        approval_record = self._gw.approvals.create_request(
            request=req,
            decision=decision,
            original_user_task=original_task,
        )
        decision.approval_id = approval_record.approval_id
        return {
            "executed": False,
            "approval_record": approval_record,
            "safe_output": None,
            "error": f"Execution halted pending human approval '{approval_record.approval_id}'.",
            "audit_event_type": "HUMAN_APPROVAL_REQUESTED",
            "audit_payload": {
                "approval_id": approval_record.approval_id,
                "action_hash": approval_record.action_hash,
                "target_resource": req.target_resource,
                "arguments": req.arguments,
            },
            "graph_trace": self._append_trace(state, "create_approval_request"),
        }

    def _reject_action(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        decision = state["decision"]
        return {
            "executed": False,
            "approval_record": None,
            "safe_output": None,
            "error": decision.decision_reason,
            "audit_event_type": "TOOL_EXECUTION_BLOCKED",
            "audit_payload": {
                "operation": req.operation.value,
                "target_resource": req.target_resource,
                "arguments": req.arguments,
                "reason": decision.decision_reason,
            },
            "graph_trace": self._append_trace(state, "reject_action"),
        }

    def _persist_audit(self, state: SecurityGraphState) -> dict[str, Any]:
        req = state["request"]
        decision = state["decision"]
        self._gw.audit.append(
            organization_id=req.organization_id,
            agent_id=req.agent_id,
            session_id=req.session_id,
            task_id=req.task_id,
            event_type=state["audit_event_type"],
            decision_id=decision.decision_id,
            tool_name=req.tool_name,
            decision=decision.decision,
            risk_level=decision.risk_level,
            policy_id=decision.policy_id,
            policy_version=decision.policy_version,
            payload=state["audit_payload"],
        )
        return {"graph_trace": self._append_trace(state, "persist_audit")}

    def _return_result(self, state: SecurityGraphState) -> dict[str, Any]:
        trace_nodes = self._append_trace(state, "return_result")
        duration = round((time.perf_counter() - state["started_at"]) * 1000, 2)
        result = ExecutionResult(
            request_id=state["request"].request_id,
            decision=state["decision"],
            executed=bool(state.get("executed", False)),
            output=state.get("safe_output"),
            error=state.get("error"),
            approval_request=state.get("approval_record"),
            execution_duration_ms=duration,
            graph_trace=trace_nodes,
            response_tainted=bool(state.get("response_tainted", False)),
            response_injection_signals=list(state.get("response_injection_signals", [])),
        )
        return {"result": result, "graph_trace": trace_nodes}

    async def ainvoke(
        self,
        request: ActionRequest,
        *,
        intent_anchor: IntentAnchor | None = None,
        capability_rules: list[CapabilityRule] | None = None,
        policy: SecurityPolicy | None = None,
    ) -> ExecutionResult:
        """Execute the full security StateGraph and fail closed on unexpected engine errors."""
        started = time.perf_counter()
        try:
            final_state: SecurityGraphState = await self._app.ainvoke(
                {
                    "request": request,
                    "intent_anchor": intent_anchor,
                    "capability_rules": capability_rules,
                    "policy": policy,
                    "started_at": started,
                    "graph_trace": [],
                }
            )
            return final_state["result"]
        except (AuthenticationError, ValidationError):
            raise
        except Exception as exc:
            # Propagate approval errors cleanly while preserving fail-closed audit if engine erred
            from trace.exceptions import ApprovalInvalidatedError

            if isinstance(exc, ApprovalInvalidatedError):
                raise
            self._gw.audit.append(
                organization_id=request.organization_id,
                agent_id=request.agent_id,
                session_id=request.session_id,
                task_id=request.task_id,
                event_type="GATEWAY_EVALUATION_ERROR_FAIL_CLOSED",
                tool_name=request.tool_name,
                decision=DecisionType.BLOCK,
                risk_level=RiskLevel.HIGH,
                payload={"error": str(exc)},
            )
            if self._gw.fail_closed:
                raise GatewayUnavailableError(
                    f"TRACE gateway failed closed during security evaluation: {exc}"
                ) from exc
            raise
