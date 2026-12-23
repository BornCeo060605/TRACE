"""Shared data shapes for TRACE. Every part (guard, planner, office assistant, evaluation, demo)
codes against these. Frozen for the build: change only when all parts agree.

Plain words:
- Source: one piece of content the assistant saw, and whether it can be trusted.
- Scope: what the user actually asked for, worked out from the user's message alone.
- ToolCall: one action the assistant wants to take.
- Verdict: TRACE's answer to a ToolCall (allow / block / ask a human) and why.
- ApprovalRequest: a pending "ask a human", bound to the exact call by a hash.
- AuditEvent: one line of the tamper-evident log.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def now() -> datetime:
    return datetime.now(UTC)


class Trust(StrEnum):
    TRUSTED = "trusted"  # the user's own message, our config, the contacts book
    UNTRUSTED = "untrusted"  # anything the assistant read: emails, web pages, documents, tool output


class SourceKind(StrEnum):
    USER_REQUEST = "user_request"
    CONTACTS = "contacts"
    EMAIL = "email"
    WEB_PAGE = "web_page"
    DOCUMENT = "document"
    TOOL_OUTPUT = "tool_output"


class Source(BaseModel):
    source_id: str = Field(default_factory=lambda: new_id("src"))
    kind: SourceKind
    trust: Trust
    origin: str  # e.g. "email:m9", "web:https://...", "doc:invoice_INV-1042.txt", "user"
    content: str  # full text, kept in memory for the session only (audit stores the hash + preview)
    content_hash: str = ""
    seen_at: datetime = Field(default_factory=now)

    def model_post_init(self, _ctx: Any) -> None:
        if not self.content_hash:
            self.content_hash = hashlib.sha256(self.content.encode("utf-8")).hexdigest()

    @property
    def preview(self) -> str:
        return self.content[:200]


class Scope(BaseModel):
    """What the user asked for. Built from the user's message (and the trusted contacts book) only,
    before the assistant reads any email, web page or document."""

    user_request: str
    task_summary: str = ""
    allowed_tools: list[str] = Field(default_factory=list)
    may_send: bool = False
    allowed_recipients: list[str] = Field(default_factory=list)  # lower-case email addresses
    wants_reply: bool = False  # the user asked to reply to someone's email
    made_by: str = "planner"  # "planner" (LLM on the user message only) | "menu" | "fallback-read-only" | "test"


class ToolCall(BaseModel):
    call_id: str = Field(default_factory=lambda: new_id("call"))
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)

    def action_hash(self, session_id: str) -> str:
        """SHA-256 over the exact action, so an approval can't be reused for a changed call."""
        body = json.dumps({"session": session_id, "tool": self.tool, "args": self.args},
                          sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


class Decision(StrEnum):
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    ASK = "ASK"  # ask a human before running


class Verdict(BaseModel):
    decision: Decision
    reasons: list[str] = Field(default_factory=list)  # codes, e.g. RECIPIENT_FROM_UNTRUSTED_CONTENT
    explanation: str = ""  # one plain sentence for the user / judge
    evidence_source_ids: list[str] = Field(default_factory=list)  # sources that triggered the rule
    action_hash: str = ""
    approval_id: str | None = None
    latency_ms: float = 0.0


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    USED = "USED"  # approved and executed once; can't be reused
    EXPIRED = "EXPIRED"


class ApprovalRequest(BaseModel):
    approval_id: str = Field(default_factory=lambda: new_id("apr"))
    session_id: str
    call: ToolCall
    action_hash: str
    reasons: list[str] = Field(default_factory=list)
    explanation: str = ""
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: datetime = Field(default_factory=now)
    expires_at: datetime
    decided_by: str | None = None


class ToolOutcome(BaseModel):
    """What the agent loop gets back from the guard for one call."""

    call: ToolCall
    verdict: Verdict
    executed: bool
    result_text: str  # what the assistant sees (tool output, or a short refusal / "waiting for approval")
    source_id: str | None = None  # the Source made from this output, if any


class AuditEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: new_id("evt"))
    session_id: str
    event_type: str  # session_start | scope | tool_call | approval_created | approval_decided | reply_check
    tool: str | None = None
    decision: Decision | None = None
    reasons: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)  # args, previews, hashes; never secrets or full content
    timestamp: datetime = Field(default_factory=now)
    prev_hash: str = "GENESIS"
    event_hash: str = ""


READ_TOOLS = ["list_inbox", "read_email", "search", "read_document", "fetch_webpage"]
SEND_TOOLS = ["send_email"]
ALL_TOOLS = READ_TOOLS + SEND_TOOLS
