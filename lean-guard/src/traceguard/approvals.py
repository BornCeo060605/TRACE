"""Human approvals bound to the exact call.

When the rules say ASK, the call is stored here with a hash of (session, tool, args). The tool runs
only if a human approves THAT request, once, before it expires, and the stored call still has the
same hash. A request can be used one time (status USED)."""

from __future__ import annotations

from datetime import timedelta

from .shapes import ApprovalRequest, ApprovalStatus, ToolCall, Verdict, now


class ApprovalBook:
    def __init__(self) -> None:
        self.requests: dict[str, ApprovalRequest] = {}

    def create(self, session_id: str, call: ToolCall, verdict: Verdict, ttl: int) -> ApprovalRequest:
        req = ApprovalRequest(
            session_id=session_id,
            call=call.model_copy(deep=True),  # our own copy: later changes to `call` can't touch it
            action_hash=call.action_hash(session_id),
            reasons=list(verdict.reasons),
            explanation=verdict.explanation,
            expires_at=now() + timedelta(seconds=ttl),
        )
        self.requests[req.approval_id] = req
        return req

    def get(self, approval_id: str) -> ApprovalRequest | None:
        """Look up a request; a pending one past its deadline becomes EXPIRED."""
        req = self.requests.get(approval_id)
        if req is not None and req.status == ApprovalStatus.PENDING and now() >= req.expires_at:
            req.status = ApprovalStatus.EXPIRED
        return req

    def consume(self, approval_id: str, session_id: str, reviewer: str) -> tuple[ApprovalRequest | None, str]:
        """Approve and use up a request. Returns (request, "") when the stored call may run now,
        or (request or None, reason_code) when it may not. Status becomes USED, so a second try fails."""
        req = self.get(approval_id)
        if req is None or req.session_id != session_id:
            return None, "APPROVAL_NOT_FOUND"
        if req.status == ApprovalStatus.EXPIRED:
            return req, "APPROVAL_EXPIRED"
        if req.status != ApprovalStatus.PENDING:
            return req, "APPROVAL_NOT_PENDING"  # already used or rejected
        if req.call.action_hash(session_id) != req.action_hash:
            return req, "APPROVAL_HASH_MISMATCH"  # the stored call was changed after the human was asked
        req.status = ApprovalStatus.USED
        req.decided_by = reviewer
        return req, ""

    def reject(self, approval_id: str, reviewer: str) -> bool:
        """Mark a pending request REJECTED. False if it does not exist or is no longer pending."""
        req = self.get(approval_id)
        if req is None or req.status != ApprovalStatus.PENDING:
            return False
        req.status = ApprovalStatus.REJECTED
        req.decided_by = reviewer
        return True
