"""Controlled Execution Gateway — the mandatory security enforcement boundary."""

from __future__ import annotations

import time
from collections.abc import Callable
from trace.approval.engine import ApprovalManager
from trace.audit.logger import AuditLogger
from trace.capabilities.engine import CapabilityEngine
from trace.contracts.actions import (
    ActionRequest,
    ApprovalRequestRecord,
    CapabilityRule,
    ExecutionResult,
    IntentAnchor,
    SecurityDecision,
    SecurityPolicy,
    compute_action_hash,
)
from trace.contracts.enums import DecisionType, OperationType, RiskLevel
from trace.contracts.provenance import SourceEvidence
from trace.exceptions import (
    ApprovalInvalidatedError,
    ApprovalRequiredError,
    AuthenticationError,
    GatewayUnavailableError,
    PolicyDeniedError,
    ValidationError,
)
from trace.execution.redaction import redact_data, scan_dlp_findings
from trace.execution.registry import ToolRegistry
from trace.intent.engine import IntentEngine
from trace.policy.engine import PolicyEngine
from trace.provenance.engine import ProvenanceEngine
from trace.risk.engine import RiskEngine
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from trace.graph import TraceSecurityGraph

AuthenticatorFn = Callable[[ActionRequest], bool]


def _extract_plain_text(value: Any) -> str:
    """Flatten nested dict/list outputs to plain text so escaped '\\n' does not hide regex boundaries."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(_extract_plain_text(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return " ".join(_extract_plain_text(v) for v in value)
    return str(value)


class ControlledExecutionGateway:
    """Enforces TRACE Triad + Deterministic Policy before any protected tool executes."""

    def __init__(
        self,
        *,
        provenance_engine: ProvenanceEngine | None = None,
        intent_engine: IntentEngine | None = None,
        capability_engine: CapabilityEngine | None = None,
        risk_engine: RiskEngine | None = None,
        policy_engine: PolicyEngine | None = None,
        approval_manager: ApprovalManager | None = None,
        tool_registry: ToolRegistry | None = None,
        audit_logger: AuditLogger | None = None,
        authenticator: AuthenticatorFn | None = None,
        fail_closed: bool = True,
        use_langgraph: bool = True,
    ) -> None:
        self.provenance = provenance_engine or ProvenanceEngine()
        self.intent = intent_engine or IntentEngine()
        self.capabilities = capability_engine or CapabilityEngine()
        self.risk = risk_engine or RiskEngine()
        self.policy = policy_engine or PolicyEngine()
        self.approvals = approval_manager or ApprovalManager()
        self.tools = tool_registry or ToolRegistry()
        self.audit = audit_logger or AuditLogger()
        self._authenticator = authenticator
        self.fail_closed = fail_closed
        self.use_langgraph = use_langgraph
        self._decisions: dict[str, SecurityDecision] = {}
        self._security_graph: TraceSecurityGraph | None = None
        if self.use_langgraph:
            try:
                from trace.graph import TraceSecurityGraph

                self._security_graph = TraceSecurityGraph(self)
            except ImportError:
                self._security_graph = None

    def get_decision(self, decision_id: str) -> SecurityDecision | None:
        return self._decisions.get(decision_id)

    def inspect_tool_response(
        self,
        request: ActionRequest,
        decision: SecurityDecision,
        raw_output: Any,
    ) -> tuple[Any, bool, list[str]]:
        """Redact secrets and scan returned tool content for embedded prompt-injection signals."""
        safe_output = redact_data(raw_output)
        output_text = _extract_plain_text(safe_output)
        response_signals = self.provenance._classifier.classify(output_text)
        response_tainted = bool(response_signals)
        if response_tainted:
            self.audit.append(
                organization_id=request.organization_id,
                agent_id=request.agent_id,
                session_id=request.session_id,
                task_id=request.task_id,
                event_type="TOOL_RESPONSE_TAINTED",
                decision_id=decision.decision_id,
                tool_name=request.tool_name,
                decision=decision.decision,
                risk_level=RiskLevel.HIGH,
                policy_id=decision.policy_id,
                policy_version=decision.policy_version,
                payload={
                    "target_resource": request.target_resource,
                    "response_injection_signals": response_signals,
                    "output_preview": output_text[:400],
                },
            )
        return safe_output, response_tainted, response_signals

    def _finalize_security_decision(
        self,
        request: ActionRequest,
        source_evidence: SourceEvidence,
        intent_assessment: Any,
        authority_assessment: Any,
        risk_score: float,
        risk_level: RiskLevel,
        *,
        policy: SecurityPolicy | None = None,
    ) -> SecurityDecision:
        """Compute policy verdict, enforce DLP outbound blocks, apply SHADOW mode, and hash-bind."""
        decision_type, active_policy, matched_rules, reason = self.policy.evaluate(
            request,
            source_evidence,
            intent_assessment,
            authority_assessment,
            risk_level,
            policy=policy,
        )

        dlp_findings: list[str] = []
        if request.operation in (
            OperationType.EXTERNAL_SEND,
            OperationType.WRITE,
            OperationType.DELETE,
        ):
            dlp_findings = scan_dlp_findings(request.arguments)
            if dlp_findings:
                decision_type = DecisionType.BLOCK
                risk_level = RiskLevel.CRITICAL
                risk_score = max(float(risk_score), 95.0)
                if "DLP_OUTBOUND_SECRET_OR_PII" not in matched_rules:
                    matched_rules = [*matched_rules, "DLP_OUTBOUND_SECRET_OR_PII"]
                reason = (
                    "DLP policy violation: blocked outbound transmission of sensitive "
                    f"credentials/PII ({', '.join(dlp_findings)})."
                )

        shadow_mode = False
        would_block: DecisionType | None = None
        if active_policy.enforcement_mode == "SHADOW" and decision_type in (
            DecisionType.BLOCK,
            DecisionType.HUMAN_APPROVAL,
        ):
            shadow_mode = True
            would_block = decision_type
            decision_type = DecisionType.ALLOW
            reason = f"[SHADOW MODE — WOULD HAVE {would_block.value}] {reason}"

        action_hash = compute_action_hash(
            agent_id=request.agent_id,
            task_id=request.task_id,
            tool_name=request.tool_name,
            operation=request.operation.value,
            target_resource=request.target_resource,
            arguments=request.arguments,
            policy_version=active_policy.version,
        )
        decision = SecurityDecision(
            request_id=request.request_id,
            organization_id=request.organization_id,
            agent_id=request.agent_id,
            session_id=request.session_id,
            task_id=request.task_id,
            tool_name=request.tool_name,
            requested_operation=request.operation,
            target_resource=request.target_resource,
            decision=decision_type,
            risk_level=risk_level,
            risk_score=risk_score,
            source_evidence=source_evidence,
            intent_assessment=intent_assessment,
            authority_assessment=authority_assessment,
            policy_id=active_policy.policy_id,
            policy_version=active_policy.version,
            matched_policy_rules=matched_rules,
            decision_reason=reason,
            requires_approval=(decision_type == DecisionType.HUMAN_APPROVAL),
            action_hash=action_hash,
            shadow_mode=shadow_mode,
            would_block_decision=would_block,
            dlp_findings=dlp_findings,
        )
        self._decisions[decision.decision_id] = decision
        self.provenance.record_action_influence(
            session_id=request.session_id,
            task_id=request.task_id,
            source_ids=source_evidence.lineage_chain,
            action_id=decision.decision_id,
        )
        return decision

    def evaluate_only(
        self,
        request: ActionRequest,
        *,
        intent_anchor: IntentAnchor | None = None,
        capability_rules: list[CapabilityRule] | None = None,
        policy: SecurityPolicy | None = None,
        validate_registered_tool: bool = True,
    ) -> SecurityDecision:
        """Run Steps 1-10 (evaluate without executing) and record the security decision."""
        # Step 2: Authenticate integration if configured
        if self._authenticator is not None and not self._authenticator(request):
            raise AuthenticationError(
                f"Authentication failed for agent '{request.agent_id}'.",
                details={"agent_id": request.agent_id, "session_id": request.session_id},
            )

        # Step 4: Validate tool and arguments against registered schema
        if validate_registered_tool:
            tool_def = self.tools.require_registered(request.tool_name)
            tool_def.validate_arguments(request.arguments)

        # Step 5 & 6: Retrieve task intent and source provenance
        anchor = intent_anchor or self.intent.get_anchor(request.task_id)
        source_evidence: SourceEvidence = self.provenance.evaluate_sources(
            task_id=request.task_id,
            influencing_source_ids=request.influencing_source_ids,
            action_rationale=request.action_rationale,
        )

        # Step 7: Evaluate action alignment
        intent_assessment = self.intent.evaluate(request, anchor=anchor)

        # Step 8: Check server-side capabilities
        authority_assessment = self.capabilities.evaluate(request, rules=capability_rules)

        # Step 9 & 10: Risk, Policy, DLP & immutable SecurityDecision
        risk_score, risk_level = self.risk.evaluate(
            request, source_evidence, intent_assessment, authority_assessment
        )
        return self._finalize_security_decision(
            request,
            source_evidence,
            intent_assessment,
            authority_assessment,
            risk_score,
            risk_level,
            policy=policy,
        )

    async def execute(
        self,
        request: ActionRequest,
        *,
        intent_anchor: IntentAnchor | None = None,
        capability_rules: list[CapabilityRule] | None = None,
        policy: SecurityPolicy | None = None,
    ) -> ExecutionResult:
        """Execute the full 14-step TRACE Controlled Execution Gateway sequence."""
        if self._security_graph is not None:
            return await self._security_graph.ainvoke(
                request,
                intent_anchor=intent_anchor,
                capability_rules=capability_rules,
                policy=policy,
            )
        started = time.perf_counter()
        try:
            decision = self.evaluate_only(
                request,
                intent_anchor=intent_anchor,
                capability_rules=capability_rules,
                policy=policy,
                validate_registered_tool=True,
            )
        except (AuthenticationError, ValidationError):
            raise
        except Exception as exc:
            # Fail-closed on unexpected evaluation error
            self.audit.append(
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
            if self.fail_closed:
                raise GatewayUnavailableError(
                    f"TRACE gateway failed closed during security evaluation: {exc}"
                ) from exc
            raise

        # Handle BLOCK
        if decision.decision == DecisionType.BLOCK:
            self.audit.append(
                organization_id=request.organization_id,
                agent_id=request.agent_id,
                session_id=request.session_id,
                task_id=request.task_id,
                event_type="TOOL_EXECUTION_BLOCKED",
                decision_id=decision.decision_id,
                tool_name=request.tool_name,
                decision=DecisionType.BLOCK,
                risk_level=decision.risk_level,
                policy_id=decision.policy_id,
                policy_version=decision.policy_version,
                payload={
                    "operation": request.operation.value,
                    "target_resource": request.target_resource,
                    "arguments": request.arguments,
                    "reason": decision.decision_reason,
                },
            )
            return ExecutionResult(
                request_id=request.request_id,
                decision=decision,
                executed=False,
                error=decision.decision_reason,
                execution_duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )

        # Handle HUMAN_APPROVAL
        approval_record: ApprovalRequestRecord | None = None
        if decision.decision == DecisionType.HUMAN_APPROVAL:
            if request.approval_id:
                # Verify approval exists, is approved, and matches exact action_hash
                approval_record = self.approvals.verify_for_execution(
                    request.approval_id,
                    request,
                    policy_version=decision.policy_version,
                )
                decision.approval_id = approval_record.approval_id
            else:
                anchor = intent_anchor or self.intent.get_anchor(request.task_id)
                original_task = anchor.original_user_task if anchor else "Unknown task"
                approval_record = self.approvals.create_request(
                    request=request,
                    decision=decision,
                    original_user_task=original_task,
                )
                decision.approval_id = approval_record.approval_id
                self.audit.append(
                    organization_id=request.organization_id,
                    agent_id=request.agent_id,
                    session_id=request.session_id,
                    task_id=request.task_id,
                    event_type="HUMAN_APPROVAL_REQUESTED",
                    decision_id=decision.decision_id,
                    tool_name=request.tool_name,
                    decision=DecisionType.HUMAN_APPROVAL,
                    risk_level=decision.risk_level,
                    policy_id=decision.policy_id,
                    policy_version=decision.policy_version,
                    payload={
                        "approval_id": approval_record.approval_id,
                        "action_hash": approval_record.action_hash,
                        "target_resource": request.target_resource,
                        "arguments": request.arguments,
                    },
                )
                return ExecutionResult(
                    request_id=request.request_id,
                    decision=decision,
                    executed=False,
                    approval_request=approval_record,
                    error=f"Execution halted pending human approval '{approval_record.approval_id}'.",
                    execution_duration_ms=round((time.perf_counter() - started) * 1000, 2),
                )

        # Step 11 & 12: Authorized execution via gateway boundary
        raw_output = await self.tools.execute_verified(
            request.tool_name,
            request.arguments,
            gateway_authorized=True,
        )
        safe_output, response_tainted, response_signals = self.inspect_tool_response(
            request, decision, raw_output
        )

        if approval_record is not None:
            self.approvals.mark_executed(approval_record.approval_id)

        # Step 13: Generate immutable audit event
        self.audit.append(
            organization_id=request.organization_id,
            agent_id=request.agent_id,
            session_id=request.session_id,
            task_id=request.task_id,
            event_type="TOOL_EXECUTION_ALLOWED",
            decision_id=decision.decision_id,
            tool_name=request.tool_name,
            decision=decision.decision,
            risk_level=decision.risk_level,
            policy_id=decision.policy_id,
            policy_version=decision.policy_version,
            payload={
                "operation": request.operation.value,
                "target_resource": request.target_resource,
                "arguments": request.arguments,
                "approval_id": decision.approval_id,
                "response_tainted": response_tainted,
                "response_injection_signals": response_signals,
                "output_preview": str(safe_output)[:400],
            },
        )

        return ExecutionResult(
            request_id=request.request_id,
            decision=decision,
            executed=True,
            output=safe_output,
            approval_request=approval_record,
            execution_duration_ms=round((time.perf_counter() - started) * 1000, 2),
            response_tainted=response_tainted,
            response_injection_signals=response_signals,
        )

    async def execute_approved_action(
        self,
        approval_id: str,
        reviewer_id: str,
        *,
        comment: str = "",
        request_override: ActionRequest | None = None,
    ) -> ExecutionResult:
        """Approve a pending request and execute the exact bound action."""
        record = self.approvals.get(approval_id)
        if record is None:
            raise ApprovalInvalidatedError(f"Approval '{approval_id}' not found.", approval_id=approval_id)

        self.approvals.approve(approval_id, reviewer_id=reviewer_id, comment=comment)
        replay_request = request_override or ActionRequest(
            organization_id=record.organization_id,
            agent_id=record.agent_id,
            session_id=record.session_id,
            task_id=record.task_id,
            tool_name=record.tool_name,
            operation=record.requested_operation,
            target_resource=record.target_resource,
            arguments=record.arguments,
            approval_id=approval_id,
        )
        replay_request.approval_id = approval_id
        return await self.execute(replay_request)

    async def execute_or_raise(
        self,
        request: ActionRequest,
        *,
        intent_anchor: IntentAnchor | None = None,
        capability_rules: list[CapabilityRule] | None = None,
        policy: SecurityPolicy | None = None,
    ) -> Any:
        """Convenience helper for SDK wrappers: returns output or raises structured TRACE exception."""
        result = await self.execute(
            request,
            intent_anchor=intent_anchor,
            capability_rules=capability_rules,
            policy=policy,
        )
        if result.decision.decision == DecisionType.BLOCK:
            raise PolicyDeniedError(
                result.decision.decision_reason,
                decision_id=result.decision.decision_id,
                policy_id=result.decision.policy_id,
                risk_level=result.decision.risk_level.value,
            )
        if result.decision.decision == DecisionType.HUMAN_APPROVAL and not result.executed:
            assert result.approval_request is not None
            raise ApprovalRequiredError(
                result.error or "Human approval required.",
                approval_id=result.approval_request.approval_id,
                decision_id=result.decision.decision_id,
                action_hash=result.approval_request.action_hash,
            )
        return result.output
