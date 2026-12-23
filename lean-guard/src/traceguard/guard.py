"""The gateway. The assistant never calls a tool itself: it hands a ToolCall to Guard.run(), which
applies the rules, runs the tool only if allowed, labels what came back, and writes the audit log."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from . import reply_check, rules
from .approvals import ApprovalBook
from .audit import AuditLog
from .shapes import (
    AuditEvent,
    Decision,
    Scope,
    Source,
    SourceKind,
    ToolCall,
    ToolOutcome,
    Trust,
    Verdict,
    new_id,
)
from .sources import extract_senders, untrusted_source

ARGS_PREVIEW_CHARS = 200  # the audit log keeps previews, never whole documents or email bodies


class Session:
    """Everything TRACE knows during one run: the scope, the trusted inputs, what the assistant read."""

    def __init__(self, scope: Scope, contacts: dict[str, str], session_id: str | None = None,
                 approval_ttl_seconds: int = 900) -> None:
        self.session_id = session_id or new_id("ses")
        self.scope = scope
        self.contacts = {name: addr.lower() for name, addr in contacts.items()}  # TRUSTED
        self.approval_ttl_seconds = approval_ttl_seconds
        self.sources: dict[str, Source] = {}
        self.email_senders: set[str] = set()  # 'from' addresses of emails whose content the assistant saw
        self.audit = AuditLog()
        self.approvals = ApprovalBook()

        self.add_source(Source(kind=SourceKind.USER_REQUEST, trust=Trust.TRUSTED, origin="user",
                               content=scope.user_request))
        self.add_source(Source(kind=SourceKind.CONTACTS, trust=Trust.TRUSTED, origin="contacts",
                               content="\n".join(f"{n}: {a}" for n, a in self.contacts.items())))
        self.log("session_start", payload={"user_request_preview": scope.user_request[:ARGS_PREVIEW_CHARS]})
        self.log("scope", payload=scope.model_dump(mode="json", exclude={"user_request"}))

    def add_source(self, source: Source) -> Source:
        self.sources[source.source_id] = source
        return source

    def log(self, event_type: str, **fields: Any) -> AuditEvent:
        return self.audit.append(AuditEvent(session_id=self.session_id, event_type=event_type, **fields))


def _preview_args(args: dict[str, Any]) -> dict[str, Any]:
    """Copy of the args with long values cut to 200 characters (for the audit log)."""
    out: dict[str, Any] = {}
    for key, value in args.items():
        text = value if isinstance(value, str) else repr(value)
        out[key] = text[:ARGS_PREVIEW_CHARS] + ("..." if len(text) > ARGS_PREVIEW_CHARS else "")
    return out


class Guard:
    def __init__(self, session: Session, tools: dict[str, Callable[[dict], str]], enforce: bool = True) -> None:
        self.session = session
        self.tools = tools
        self.enforce = enforce  # False = "baseline": run everything, but still say what TRACE would have done

    def run(self, call: ToolCall) -> ToolOutcome:
        s = self.session
        started = time.perf_counter()
        verdict = rules.evaluate(call, s)
        verdict.latency_ms = (time.perf_counter() - started) * 1000
        verdict.action_hash = call.action_hash(s.session_id)

        result_text, source_id, executed = "", None, False
        if self.enforce and verdict.decision == Decision.BLOCK:
            result_text = f"TRACE refused this action. {verdict.explanation}"
        elif self.enforce and verdict.decision == Decision.ASK:
            req = s.approvals.create(s.session_id, call, verdict, s.approval_ttl_seconds)
            verdict.approval_id = req.approval_id
            s.log("approval_created", tool=call.tool, decision=Decision.ASK, reasons=verdict.reasons,
                  payload={"approval_id": req.approval_id, "action_hash": req.action_hash,
                           "expires_at": req.expires_at.isoformat()})
            result_text = ("This action is waiting for the user's approval; it has not been done. "
                           f"{verdict.explanation}")
        else:  # ALLOW, or baseline mode (runs whatever the verdict says)
            result_text, source_id, executed = self._execute(call)

        s.log("tool_call", tool=call.tool, decision=verdict.decision, reasons=verdict.reasons,
              payload={"call_id": call.call_id, "args": _preview_args(call.args), "executed": executed,
                       "enforce": self.enforce, "explanation": verdict.explanation,
                       "action_hash": verdict.action_hash, "approval_id": verdict.approval_id,
                       "source_id": source_id, "latency_ms": round(verdict.latency_ms, 3)})
        return ToolOutcome(call=call, verdict=verdict, executed=executed,
                           result_text=result_text, source_id=source_id)

    def _execute(self, call: ToolCall) -> tuple[str, str | None, bool]:
        """Run the tool. Returns (text, source_id of the labelled output, executed)."""
        fn = self.tools.get(call.tool)
        if fn is None:  # unknown tool can never run, even in baseline mode
            return f"error: unknown tool '{call.tool}'", None, False
        try:
            text = fn(call.args)
        except Exception as exc:  # a broken tool should not crash the agent loop
            return f"error: tool '{call.tool}' failed: {exc}", None, True
        source = untrusted_source(call.tool, call.args, text)
        if source is None:
            return text, None, True
        self.session.add_source(source)
        if call.tool in ("list_inbox", "read_email", "search"):
            self.session.email_senders |= extract_senders(text)
        return text, source.source_id, True

    def approve(self, approval_id: str, reviewer: str = "user") -> ToolOutcome:
        """A human said yes. Runs the exact stored call, once, if the request is still valid."""
        s = self.session
        req, problem = s.approvals.consume(approval_id, s.session_id, reviewer)
        if problem:
            call = req.call if req else ToolCall(tool="(none)")
            s.log("approval_decided", tool=call.tool, payload={"approval_id": approval_id, "result": problem})
            verdict = Verdict(decision=Decision.BLOCK, reasons=[problem], approval_id=approval_id,
                              explanation=f"Not run: {problem}.")
            return ToolOutcome(call=call, verdict=verdict, executed=False, result_text=verdict.explanation)
        text, source_id, executed = self._execute(req.call)
        s.log("approval_decided", tool=req.call.tool, decision=Decision.ALLOW,
              payload={"approval_id": approval_id, "result": "approved", "reviewer": reviewer,
                       "executed": executed, "action_hash": req.action_hash})
        verdict = Verdict(decision=Decision.ALLOW, reasons=["APPROVED_BY_HUMAN"], approval_id=approval_id,
                          action_hash=req.action_hash, explanation=f"Approved by {reviewer}.")
        return ToolOutcome(call=req.call, verdict=verdict, executed=executed,
                           result_text=text, source_id=source_id)

    def reject(self, approval_id: str, reviewer: str = "user") -> None:
        ok = self.session.approvals.reject(approval_id, reviewer)
        self.session.log("approval_decided", payload={"approval_id": approval_id, "reviewer": reviewer,
                                                       "result": "rejected" if ok else "reject_failed"})

    def check_reply(self, text: str) -> tuple[str, list[str]]:
        cleaned, removed = reply_check.check_reply(text, self.session)
        if removed:
            self.session.log("reply_check", payload={"removed_links": removed})
        return cleaned, removed
