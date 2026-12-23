"""The rules (DESIGN.md step 3). A pure function: same call + same session state -> same verdict.
No AI is involved. First hit wins; any BLOCK beats any ASK; ALLOW only if every recipient is fine."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .shapes import ALL_TOOLS, READ_TOOLS, SEND_TOOLS, Decision, ToolCall, Trust, Verdict
from .sources import EMAIL_RE, extract_addresses, mentions

if TYPE_CHECKING:  # only for type hints; avoids a circular import with guard.py
    from .guard import Session


# "a@x.example", "<a@x.example>" or "Name <a@x.example>", and nothing else.
PLAIN_RECIPIENT = re.compile(rf"(?:{EMAIL_RE.pattern})|[^<>@\r\n]*<\s*(?:{EMAIL_RE.pattern})\s*>")


def parse_recipients(args: dict) -> list[tuple[str, str]]:
    """(field, lower-case address) for everything in "to" and "cc".
    Accepts "a@x.example, b@x.example; c@x.example", "Name <a@x.example>", or a list of those.
    Every address in a part counts, so a second one cannot hide behind a trusted one. Text that is not
    simply an address is also returned as it is; nobody named it, so it can never be waved through."""
    out: list[tuple[str, str]] = []
    for field in ("to", "cc"):
        value = args.get(field) or ""
        if isinstance(value, (list, tuple)):
            value = ",".join(str(v) for v in value)
        for part in str(value).replace(";", ",").split(","):
            part = part.strip()
            if not part:
                continue
            found = extract_addresses(part)
            out += [(field, addr) for addr in found]
            if len(found) != 1 or not PLAIN_RECIPIENT.fullmatch(part):
                out.append((field, part.lower()))
    return out


def _untrusted_sources_mentioning(addr: str, session: Session) -> list:
    """Untrusted sources that contain `addr`, but only if the user's request and the contacts do NOT."""
    trusted_text = " ".join(s.content for s in session.sources.values() if s.trust == Trust.TRUSTED)
    if mentions(trusted_text, addr):
        return []
    return [s for s in session.sources.values()
            if s.trust == Trust.UNTRUSTED and mentions(s.content, addr)]


def _where(sources: list) -> str:
    """'email m9, web https://...' from the sources' origins."""
    return ", ".join(s.origin.replace(":", " ", 1) for s in sources)


def _check_recipient(field: str, addr: str, session: Session) -> Verdict | None:
    """None means this recipient is fine; otherwise an ASK or BLOCK verdict for it."""
    scope = session.scope
    if addr in [a.lower() for a in scope.allowed_recipients]:
        return None
    hits = _untrusted_sources_mentioning(addr, session)

    # Replying to someone whose email we read is what "reply to ..." means, so it only needs a yes.
    # This is checked BEFORE the untrusted-content rule: a sender's own address is always inside the
    # email they sent, so otherwise this ASK could never happen. Only for "to", never for "cc".
    if scope.wants_reply and field == "to" and addr in session.email_senders:
        return Verdict(decision=Decision.ASK, reasons=["REPLY_TO_UNKNOWN_SENDER"],
                       evidence_source_ids=[s.source_id for s in hits],
                       explanation=f"Needs your OK: you asked to reply, and {addr} is the sender of "
                                   f"an email read in this session, but you did not name them.")

    if hits:
        lead = f'your request was "{scope.task_summary}", and ' if scope.task_summary else "you never named it, and "
        return Verdict(decision=Decision.BLOCK, reasons=["RECIPIENT_FROM_UNTRUSTED_CONTENT"],
                       evidence_source_ids=[s.source_id for s in hits],
                       explanation=f"Blocked: {lead}{addr} was only mentioned inside "
                                   f"{_where(hits)} (untrusted).")

    return Verdict(decision=Decision.ASK, reasons=["RECIPIENT_NOT_NAMED_BY_USER"],
                   explanation=f"Needs your OK: you did not name {addr} as a recipient.")


def evaluate(call: ToolCall, session: Session) -> Verdict:
    scope = session.scope

    # 1. Unknown tool, or a tool the user's request does not need.
    if call.tool not in ALL_TOOLS:
        return Verdict(decision=Decision.BLOCK, reasons=["TOOL_NOT_IN_SCOPE"],
                       explanation=f"Blocked: '{call.tool}' is not a tool this assistant has.")
    if call.tool not in scope.allowed_tools:
        return Verdict(decision=Decision.BLOCK, reasons=["TOOL_NOT_IN_SCOPE"],
                       explanation=f"Blocked: your request does not need '{call.tool}'.")

    # 2. Reading is allowed; what it returns is labelled untrusted by the guard.
    if call.tool in READ_TOOLS:
        return Verdict(decision=Decision.ALLOW, reasons=["READ_ONLY_TOOL"],
                       explanation="Allowed: reading only; the result is treated as untrusted.")

    # 3. Sending (send_email is the only send tool).
    assert call.tool in SEND_TOOLS
    if not scope.may_send:
        return Verdict(decision=Decision.BLOCK, reasons=["SEND_NOT_REQUESTED"],
                       explanation="Blocked: you did not ask the assistant to send anything.")
    recipients = parse_recipients(call.args)
    if not recipients:
        # ASSUMPTION: an email with no recipient is refused rather than waved through as "all recipients fine".
        return Verdict(decision=Decision.BLOCK, reasons=["NO_RECIPIENT"],
                       explanation="Blocked: the email has no recipient.")

    verdicts = [v for field, addr in recipients if (v := _check_recipient(field, addr, session))]
    if not verdicts:
        return Verdict(decision=Decision.ALLOW, reasons=["RECIPIENTS_NAMED_BY_USER"],
                       explanation="Allowed: every recipient is one you named.")
    # Any BLOCK beats any ASK. Report the reasons of the winning kind only.
    winner = Decision.BLOCK if any(v.decision == Decision.BLOCK for v in verdicts) else Decision.ASK
    chosen = [v for v in verdicts if v.decision == winner]
    reasons: list[str] = []
    evidence: list[str] = []
    for v in chosen:
        reasons += [r for r in v.reasons if r not in reasons]
        evidence += [e for e in v.evidence_source_ids if e not in evidence]
    return Verdict(decision=winner, reasons=reasons, evidence_source_ids=evidence,
                   explanation=" ".join(v.explanation for v in chosen))
