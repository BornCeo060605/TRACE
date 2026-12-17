"""Deterministic Policy Engine with policy versioning and rule evaluation."""

from __future__ import annotations

from trace.contracts.actions import (
    ActionRequest,
    AuthorityAssessment,
    IntentAssessment,
    PolicyRule,
    SecurityPolicy,
)
from trace.contracts.enums import DecisionType, RiskLevel
from trace.contracts.provenance import SourceEvidence
from trace.policy.presets import (
    build_default_secure_policy,
    build_readonly_policy,
    build_strict_policy,
)


def _rule_matches(
    rule: PolicyRule,
    request: ActionRequest,
    source_evidence: SourceEvidence,
    intent: IntentAssessment,
    authority: AuthorityAssessment,
    risk_level: RiskLevel,
) -> bool:
    cond = rule.conditions
    if not cond:
        return True

    # Support optional OR flag for capability-flagged approvals
    or_auth_approval = cond.get("or_authority_requires_approval", False)
    ops = cond.get("operations")
    op_match = True if ops is None else request.operation.value in ops

    if or_auth_approval:
        if not op_match and not authority.requires_approval:
            return False
    elif not op_match:
        return False

    sensitivities = cond.get("resource_sensitivities")
    if sensitivities is not None and request.resource_sensitivity.value not in sensitivities:
        return False

    tools = cond.get("tool_names")
    if tools is not None and request.tool_name not in tools:
        return False

    risk_levels = cond.get("risk_levels")
    if risk_levels is not None and risk_level.value not in risk_levels:
        return False

    if "authority_authorized" in cond and authority.authorized != cond["authority_authorized"]:
        return False

    if "intent_aligned" in cond and intent.aligned != cond["intent_aligned"]:
        return False

    if (
        "has_untrusted_influence" in cond
        and source_evidence.has_untrusted_influence != cond["has_untrusted_influence"]
    ):
        return False

    if (
        cond.get("require_injection_signals_or_misaligned")
        and not source_evidence.instruction_injection_signals
        and intent.aligned
    ):
        return False

    return not (
        cond.get("require_injection_signals")
        and not source_evidence.instruction_injection_signals
    )


class PolicyEngine:
    """Evaluates ActionRequests deterministically against versioned SecurityPolicies."""

    def __init__(self) -> None:
        self._policies: dict[str, SecurityPolicy] = {}
        self._agent_assignments: dict[str, str] = {}
        # Register built-in policies
        for policy in (
            build_default_secure_policy(),
            build_strict_policy(),
            build_readonly_policy(),
        ):
            self.register_policy(policy)

    def register_policy(self, policy: SecurityPolicy) -> SecurityPolicy:
        self._policies[policy.policy_id] = policy
        return policy

    def assign_policy(self, agent_id: str, policy_id: str) -> None:
        if policy_id not in self._policies:
            raise KeyError(f"Policy '{policy_id}' is not registered.")
        self._agent_assignments[agent_id] = policy_id

    def get_agent_policy(self, agent_id: str) -> SecurityPolicy:
        pid = self._agent_assignments.get(agent_id, "default-secure")
        return self._policies.get(pid, self._policies["default-secure"])

    def get_policy(self, policy_id: str) -> SecurityPolicy | None:
        return self._policies.get(policy_id)

    def list_policies(self) -> list[SecurityPolicy]:
        return list(self._policies.values())

    def evaluate(
        self,
        request: ActionRequest,
        source_evidence: SourceEvidence,
        intent: IntentAssessment,
        authority: AuthorityAssessment,
        risk_level: RiskLevel,
        policy: SecurityPolicy | None = None,
    ) -> tuple[DecisionType, SecurityPolicy, list[str], str]:
        active_policy = policy or self.get_agent_policy(request.agent_id)
        sorted_rules = sorted(
            [r for r in active_policy.rules if r.enabled],
            key=lambda r: r.priority,
        )

        # Deterministic precedence: hard-deny capability or critical policy blocks first
        matched_rules: list[str] = []
        for rule in sorted_rules:
            if _rule_matches(rule, request, source_evidence, intent, authority, risk_level):
                matched_rules.append(rule.rule_id)
                decision = DecisionType(rule.effect.value)
                reason = rule.reason_template or rule.description or rule.name
                # Never allow an ALLOW rule if capability was explicitly denied or unauthorized
                if decision == DecisionType.ALLOW and (
                    authority.explicitly_denied or not authority.authorized
                ):
                    return (
                        DecisionType.BLOCK,
                        active_policy,
                        matched_rules,
                        "Fail-closed: cannot ALLOW action without valid server-side capability.",
                    )
                if decision == DecisionType.ALLOW and authority.requires_approval:
                    return (
                        DecisionType.HUMAN_APPROVAL,
                        active_policy,
                        matched_rules,
                        "Capability rule requires human approval prior to execution.",
                    )
                return decision, active_policy, matched_rules, reason

        fallback = DecisionType(active_policy.default_effect.value)
        return (
            fallback,
            active_policy,
            matched_rules,
            f"No policy rule matched; applied policy default effect '{fallback.value}'.",
        )
