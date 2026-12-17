"""Authority Intelligence & Capability Enforcement Engine.

Implements server-side least-privilege capability-based authorization across
agent, tool, resource, and operation dimensions with read/write separation
and time-bound permissions.
"""

from __future__ import annotations

import fnmatch
from datetime import UTC, datetime
from trace.contracts.actions import ActionRequest, AuthorityAssessment, CapabilityRule
from trace.contracts.enums import ResourceSensitivity

_SENSITIVITY_ORDER: dict[ResourceSensitivity, int] = {
    ResourceSensitivity.PUBLIC: 0,
    ResourceSensitivity.INTERNAL: 1,
    ResourceSensitivity.CONFIDENTIAL: 2,
    ResourceSensitivity.RESTRICTED: 3,
    ResourceSensitivity.SECRET: 4,
}


def _match_any(value: str, patterns: list[str]) -> bool:
    if not patterns:
        return False
    val = value.lower()
    for pat in patterns:
        p = pat.lower()
        if p == "*" or fnmatch.fnmatch(val, p) or (p.endswith("/*") and val.startswith(p[:-1])):
            return True
    return False


class CapabilityEngine:
    """Evaluates whether an agent holds explicit capabilities for an ActionRequest."""

    def __init__(self) -> None:
        self._rules_by_agent: dict[str, list[CapabilityRule]] = {}

    def set_agent_capabilities(self, agent_id: str, rules: list[CapabilityRule]) -> None:
        self._rules_by_agent[agent_id] = list(rules)

    def add_rule(self, rule: CapabilityRule) -> None:
        self._rules_by_agent.setdefault(rule.agent_id, []).append(rule)

    def get_agent_rules(self, agent_id: str) -> list[CapabilityRule]:
        return list(self._rules_by_agent.get(agent_id, []))

    def evaluate(
        self,
        request: ActionRequest,
        rules: list[CapabilityRule] | None = None,
        now: datetime | None = None,
    ) -> AuthorityAssessment:
        current_time = now or datetime.now(UTC)
        candidate_rules = rules if rules is not None else self._rules_by_agent.get(request.agent_id, [])
        active_rules = [
            r
            for r in candidate_rules
            if (r.tool_name == "*" or fnmatch.fnmatch(request.tool_name, r.tool_name))
            and (r.expires_at is None or r.expires_at > current_time)
        ]

        if not active_rules:
            return AuthorityAssessment(
                authorized=False,
                requires_approval=False,
                explicitly_denied=False,
                matched_rule_ids=[],
                reasons=[
                    f"Least-privilege default deny: no active capability rule for agent '{request.agent_id}' "
                    f"on tool '{request.tool_name}'."
                ],
            )

        matched_ids: list[str] = []
        reasons: list[str] = []
        target = request.target_resource or ""

        # Phase 1: Check explicit denies first (deny always overrides allow)
        for rule in active_rules:
            if request.operation in rule.denied_operations:
                return AuthorityAssessment(
                    authorized=False,
                    requires_approval=False,
                    explicitly_denied=True,
                    matched_rule_ids=[rule.rule_id],
                    reasons=[
                        f"Operation '{request.operation.value}' is explicitly denied by capability rule '{rule.rule_id}'."
                    ],
                )
            if target and _match_any(target, rule.denied_resource_patterns):
                return AuthorityAssessment(
                    authorized=False,
                    requires_approval=False,
                    explicitly_denied=True,
                    matched_rule_ids=[rule.rule_id],
                    reasons=[
                        f"Resource '{target}' matches denied resource pattern in capability rule '{rule.rule_id}'."
                    ],
                )

        # Phase 2: Check approval-required operations
        requires_approval = False
        authorized = False
        for rule in active_rules:
            resource_ok = True
            if rule.allowed_resource_patterns:
                resource_ok = _match_any(target, rule.allowed_resource_patterns) if target else False

            sensitivity_ok = (
                _SENSITIVITY_ORDER[request.resource_sensitivity]
                <= _SENSITIVITY_ORDER[rule.max_sensitivity]
            )

            if not resource_ok:
                reasons.append(
                    f"Rule '{rule.rule_id}' does not permit target resource '{target}'."
                )
                continue
            if not sensitivity_ok:
                reasons.append(
                    f"Rule '{rule.rule_id}' max sensitivity '{rule.max_sensitivity.value}' "
                    f"exceeded by '{request.resource_sensitivity.value}'."
                )
                continue

            if request.operation in rule.approval_required_operations:
                matched_ids.append(rule.rule_id)
                authorized = True
                requires_approval = True
                reasons.append(
                    f"Operation '{request.operation.value}' requires human approval under rule '{rule.rule_id}'."
                )
            elif request.operation in rule.allowed_operations:
                matched_ids.append(rule.rule_id)
                authorized = True
                reasons.append(
                    f"Capability granted by rule '{rule.rule_id}' for '{request.operation.value}' on '{target or '*'}'."
                )

        if not authorized and not reasons:
            reasons.append(
                f"Operation '{request.operation.value}' is not permitted by agent capability rules."
            )

        return AuthorityAssessment(
            authorized=authorized,
            requires_approval=requires_approval,
            explicitly_denied=False,
            matched_rule_ids=matched_ids,
            reasons=reasons,
        )
