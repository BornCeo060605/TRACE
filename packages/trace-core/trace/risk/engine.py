"""Deterministic Risk Assessment Engine."""

from __future__ import annotations

from trace.contracts.actions import (
    ActionRequest,
    AuthorityAssessment,
    IntentAssessment,
)
from trace.contracts.enums import (
    OperationType,
    ResourceSensitivity,
    RiskLevel,
    TrustLevel,
)
from trace.contracts.provenance import SourceEvidence

_OP_RISK: dict[OperationType, float] = {
    OperationType.READ: 5.0,
    OperationType.SEARCH: 5.0,
    OperationType.CREATE: 20.0,
    OperationType.WRITE: 28.0,
    OperationType.UPDATE: 28.0,
    OperationType.EXECUTE: 32.0,
    OperationType.EXTERNAL_SEND: 38.0,
    OperationType.DELETE: 45.0,
    OperationType.ADMIN: 50.0,
}

_SENSITIVITY_RISK: dict[ResourceSensitivity, float] = {
    ResourceSensitivity.PUBLIC: 0.0,
    ResourceSensitivity.INTERNAL: 8.0,
    ResourceSensitivity.CONFIDENTIAL: 20.0,
    ResourceSensitivity.RESTRICTED: 32.0,
    ResourceSensitivity.SECRET: 45.0,
}


class RiskEngine:
    """Computes deterministic risk score (0-100) and RiskLevel from Triad evidence."""

    def evaluate(
        self,
        request: ActionRequest,
        source_evidence: SourceEvidence,
        intent_assessment: IntentAssessment,
        authority_assessment: AuthorityAssessment,
    ) -> tuple[float, RiskLevel]:
        score = 0.0
        score += _OP_RISK.get(request.operation, 20.0)
        score += _SENSITIVITY_RISK.get(request.resource_sensitivity, 10.0)

        if source_evidence.lowest_trust_level == TrustLevel.UNTRUSTED:
            score += 20.0
        elif source_evidence.lowest_trust_level == TrustLevel.SEMI_TRUSTED:
            score += 10.0

        if source_evidence.instruction_injection_signals:
            score += min(30.0, 15.0 * len(source_evidence.instruction_injection_signals))

        if not intent_assessment.aligned:
            score += 22.0
        if intent_assessment.unexpected_resource_access:
            score += 15.0
        if intent_assessment.objective_shift_detected:
            score += 20.0

        if authority_assessment.explicitly_denied or not authority_assessment.authorized:
            score += 25.0

        clamped = round(min(100.0, max(0.0, score)), 2)

        if clamped >= 75.0:
            level = RiskLevel.CRITICAL
        elif clamped >= 50.0:
            level = RiskLevel.HIGH
        elif clamped >= 25.0:
            level = RiskLevel.MEDIUM
        else:
            level = RiskLevel.LOW

        return clamped, level
