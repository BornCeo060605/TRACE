"""Human Approval Workflow Manager.

Binds every approval request to an exact cryptographic action_hash so any
material change to agent, tool, operation, resource, arguments, or policy
version automatically invalidates prior approval.
"""

from __future__ import annotations

from datetime import UTC, datetime
from trace.contracts.actions import (
    ActionRequest,
    ApprovalRequestRecord,
    SecurityDecision,
    compute_action_hash,
)
from trace.contracts.enums import ApprovalStatus
from trace.exceptions import ApprovalInvalidatedError


class ApprovalManager:
    """Manages approval requests, reviewer decisions, and hash-bound verification."""

    def __init__(self) -> None:
        self._approvals: dict[str, ApprovalRequestRecord] = {}

    def create_request(
        self,
        request: ActionRequest,
        decision: SecurityDecision,
        original_user_task: str,
    ) -> ApprovalRequestRecord:
        action_hash = decision.action_hash or compute_action_hash(
            agent_id=request.agent_id,
            task_id=request.task_id,
            tool_name=request.tool_name,
            operation=request.operation.value,
            target_resource=request.target_resource,
            arguments=request.arguments,
            policy_version=decision.policy_version,
        )
        record = ApprovalRequestRecord(
            decision_id=decision.decision_id,
            organization_id=request.organization_id,
            agent_id=request.agent_id,
            session_id=request.session_id,
            task_id=request.task_id,
            tool_name=request.tool_name,
            requested_operation=request.operation,
            target_resource=request.target_resource,
            arguments=request.arguments,
            original_user_task=original_user_task,
            source_evidence=decision.source_evidence,
            risk_level=decision.risk_level,
            reason=decision.decision_reason,
            policy_id=decision.policy_id,
            policy_version=decision.policy_version,
            action_hash=action_hash,
        )
        self._approvals[record.approval_id] = record
        return record

    def get(self, approval_id: str) -> ApprovalRequestRecord | None:
        return self._approvals.get(approval_id)

    def list_pending(self, organization_id: str | None = None) -> list[ApprovalRequestRecord]:
        return [
            a
            for a in self._approvals.values()
            if a.status == ApprovalStatus.PENDING
            and (organization_id is None or a.organization_id == organization_id)
        ]

    def approve(
        self, approval_id: str, reviewer_id: str, comment: str = ""
    ) -> ApprovalRequestRecord:
        record = self._approvals.get(approval_id)
        if record is None:
            raise ApprovalInvalidatedError(f"Approval '{approval_id}' not found.", approval_id=approval_id)
        if record.status != ApprovalStatus.PENDING:
            raise ApprovalInvalidatedError(
                f"Approval '{approval_id}' is in status '{record.status.value}', cannot approve.",
                approval_id=approval_id,
            )
        record.status = ApprovalStatus.APPROVED
        record.reviewer_id = reviewer_id
        record.reviewer_comment = comment
        record.decided_at = datetime.now(UTC)
        return record

    def reject(
        self, approval_id: str, reviewer_id: str, comment: str = ""
    ) -> ApprovalRequestRecord:
        record = self._approvals.get(approval_id)
        if record is None:
            raise ApprovalInvalidatedError(f"Approval '{approval_id}' not found.", approval_id=approval_id)
        if record.status != ApprovalStatus.PENDING:
            raise ApprovalInvalidatedError(
                f"Approval '{approval_id}' is in status '{record.status.value}', cannot reject.",
                approval_id=approval_id,
            )
        record.status = ApprovalStatus.REJECTED
        record.reviewer_id = reviewer_id
        record.reviewer_comment = comment
        record.decided_at = datetime.now(UTC)
        return record

    def verify_for_execution(
        self,
        approval_id: str,
        request: ActionRequest,
        policy_version: str,
    ) -> ApprovalRequestRecord:
        """Verify that an approval exists, is APPROVED, and matches the exact ActionRequest hash."""
        record = self._approvals.get(approval_id)
        if record is None:
            raise ApprovalInvalidatedError(
                f"Approval '{approval_id}' does not exist.", approval_id=approval_id
            )
        if record.status != ApprovalStatus.APPROVED:
            raise ApprovalInvalidatedError(
                f"Approval '{approval_id}' is not approved (status={record.status.value}).",
                approval_id=approval_id,
            )
        if record.expires_at and record.expires_at <= datetime.now(UTC):
            record.status = ApprovalStatus.EXPIRED
            raise ApprovalInvalidatedError(
                f"Approval '{approval_id}' has expired.", approval_id=approval_id
            )

        current_hash = compute_action_hash(
            agent_id=request.agent_id,
            task_id=request.task_id,
            tool_name=request.tool_name,
            operation=request.operation.value,
            target_resource=request.target_resource,
            arguments=request.arguments,
            policy_version=policy_version,
        )
        if current_hash != record.action_hash:
            record.status = ApprovalStatus.INVALIDATED
            raise ApprovalInvalidatedError(
                "Action request or policy context changed after approval; previous approval invalidated.",
                approval_id=approval_id,
                details={"expected_hash": record.action_hash, "actual_hash": current_hash},
            )
        return record

    def mark_executed(self, approval_id: str) -> None:
        record = self._approvals.get(approval_id)
        if record:
            record.status = ApprovalStatus.EXECUTED
