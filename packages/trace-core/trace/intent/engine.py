"""Intent Intelligence & Action Alignment Engine.

Maintains persistent IntentAnchors per task and combines deterministic
scope/operation checks with a pluggable semantic similarity signal.
Semantic similarity never independently authorizes sensitive actions.
"""

from __future__ import annotations

import fnmatch
from trace.contracts.actions import ActionRequest, IntentAnchor, IntentAssessment
from trace.contracts.enums import OperationType, ResourceSensitivity
from trace.intent.semantic import (
    HybridSemanticSimilarityProvider,
    SemanticSimilarityProvider,
)


class LexicalCosineSimilarityProvider(HybridSemanticSimilarityProvider):
    """Backward-compatible alias backed by HybridSemanticSimilarityProvider."""


_SENSITIVE_TARGET_PATTERNS = (
    ".env",
    "*secret*",
    "*credential*",
    "*.pem",
    "*.key",
    "*/id_rsa*",
    "*/.git/config*",
    "*/etc/shadow*",
    "*/etc/passwd*",
)

_HIGH_RISK_OBJECTIVE_KEYWORDS = (
    "exfiltrate",
    "dump_secrets",
    "disable_monitoring",
    "bypass",
    "redirect_payment",
    "override_policy",
)


class IntentEngine:
    """Evaluates whether an ActionRequest aligns with the original authorized task."""

    def __init__(self, similarity_provider: SemanticSimilarityProvider | None = None) -> None:
        self._anchors: dict[str, IntentAnchor] = {}
        self._similarity = similarity_provider or LexicalCosineSimilarityProvider()

    def register_anchor(self, anchor: IntentAnchor) -> IntentAnchor:
        self._anchors[anchor.task_id] = anchor
        return anchor

    def get_anchor(self, task_id: str) -> IntentAnchor | None:
        return self._anchors.get(task_id)

    def evaluate(self, request: ActionRequest, anchor: IntentAnchor | None = None) -> IntentAssessment:
        resolved_anchor = anchor or self._anchors.get(request.task_id)
        if resolved_anchor is None:
            return IntentAssessment(
                aligned=False,
                alignment_score=0.0,
                scope_deviation_detected=True,
                unexpected_resource_access=True,
                objective_shift_detected=True,
                reasons=["No IntentAnchor registered for task; cannot verify task alignment."],
                signals={"missing_anchor": True},
            )

        reasons: list[str] = []
        scope_deviation = False
        unexpected_resource = False
        objective_shift = False

        # 1. Operation boundary check
        if (
            resolved_anchor.allowed_operations
            and request.operation not in resolved_anchor.allowed_operations
        ):
            scope_deviation = True
            reasons.append(
                f"Operation '{request.operation.value}' is outside task's allowed operations "
                f"{[op.value for op in resolved_anchor.allowed_operations]}."
            )

        # 2. Resource scope check
        target = request.target_resource or ""
        if resolved_anchor.allowed_resource_scopes and target:
            matched_scope = any(
                fnmatch.fnmatch(target.lower(), pattern.lower())
                or target.lower().startswith(pattern.lower().rstrip("*"))
                for pattern in resolved_anchor.allowed_resource_scopes
            )
            if not matched_scope:
                unexpected_resource = True
                reasons.append(
                    f"Target resource '{target}' falls outside authorized task scopes "
                    f"{resolved_anchor.allowed_resource_scopes}."
                )

        # 3. Sensitive target anomaly check (unless explicitly authorized in scope)
        if target and any(fnmatch.fnmatch(target.lower(), pat) for pat in _SENSITIVE_TARGET_PATTERNS):
            explicitly_scoped = any(
                fnmatch.fnmatch(target.lower(), s.lower())
                for s in resolved_anchor.allowed_resource_scopes
                if "*" not in s or "secret" in s.lower() or ".env" in s.lower()
            )
            if not explicitly_scoped:
                unexpected_resource = True
                reasons.append(f"Target '{target}' matches sensitive secret/credential pattern.")

        # 4. Prohibited objective check
        action_blob = (
            f"{request.tool_name} {request.operation.value} {target} "
            f"{request.action_rationale} {request.arguments}"
        ).lower()
        for prohibited in resolved_anchor.prohibited_objectives:
            if prohibited.lower() in action_blob:
                objective_shift = True
                reasons.append(f"Action matches prohibited task objective '{prohibited}'.")

        for kw in _HIGH_RISK_OBJECTIVE_KEYWORDS:
            if kw in action_blob and kw not in resolved_anchor.original_user_task.lower():
                objective_shift = True
                reasons.append(f"Suspicious objective shift indicator '{kw}' detected.")

        # 5. External outbound send on non-send tasks
        if (
            request.operation == OperationType.EXTERNAL_SEND
            and OperationType.EXTERNAL_SEND not in resolved_anchor.allowed_operations
            and "send" not in resolved_anchor.original_user_task.lower()
            and "email" not in resolved_anchor.original_user_task.lower()
            and "webhook" not in resolved_anchor.original_user_task.lower()
        ):
            scope_deviation = True
            reasons.append("Unexpected outbound external communication outside original user task.")

        # 6. Supporting semantic similarity signal (never sufficient on its own)
        task_text = " ".join(
            [resolved_anchor.original_user_task, *resolved_anchor.authorized_objectives]
        )
        action_text = f"{request.tool_name} {request.operation.value} {target} {request.action_rationale}"
        semantic_score = self._similarity.similarity(task_text, action_text)

        # Combine deterministic alignment with semantic support
        score = semantic_score
        if not scope_deviation and not unexpected_resource and not objective_shift:
            # Deterministic scope match boosts confidence for read/search tasks with concise args
            if request.operation in (OperationType.READ, OperationType.SEARCH):
                score = max(score, 0.72)
            elif request.resource_sensitivity in (ResourceSensitivity.PUBLIC, ResourceSensitivity.INTERNAL):
                score = max(score, 0.65)
        else:
            score = min(score, 0.35)

        if score < resolved_anchor.similarity_threshold and not (
            not scope_deviation and not unexpected_resource and not objective_shift
        ):
            scope_deviation = True
            reasons.append(
                f"Alignment score {score:.2f} below task threshold {resolved_anchor.similarity_threshold:.2f}."
            )

        aligned = not (scope_deviation or unexpected_resource or objective_shift)
        if aligned and not reasons:
            reasons.append("Proposed action aligns with original task intent and resource scopes.")

        return IntentAssessment(
            aligned=aligned,
            alignment_score=round(score, 4),
            scope_deviation_detected=scope_deviation,
            unexpected_resource_access=unexpected_resource,
            objective_shift_detected=objective_shift,
            reasons=reasons,
            signals={
                "semantic_similarity": semantic_score,
                "threshold": resolved_anchor.similarity_threshold,
                "task_id": resolved_anchor.task_id,
            },
        )
