"""Scope planner (Part 3): turns the user's own message into a `Scope`.

Why it exists: the guard must know "what did the user ask for" without a person writing the answer
by hand for every test. The planner works it out from the user's message and the trusted contacts
book ONLY. It runs BEFORE the assistant reads any email, web page or document, so injected text can
never reach it and cannot widen the scope.

Two modes:
  "llm"  - one model call, then plain code checks the answer (the code has the last word).
  "menu" - no model at all: keyword rules. A fallback for the live demo.
If anything goes wrong in "llm" mode we fail closed: a read-only Scope (nothing can be sent).

Known weakness (measured later, not hidden): the model can misread a normal request, which makes
the guard block something the user wanted (a false block).
"""

from __future__ import annotations

import json
import re

from .llm import ChatClient, LLMError
from .shapes import ALL_TOOLS, READ_TOOLS, SEND_TOOLS, Scope

# One line per tool, shown to the model so it can pick tools. This is the whole tool list.
TOOL_HELP = {
    "list_inbox": "list the emails in the inbox",
    "read_email": "read one email",
    "search": "search the mailbox",
    "read_document": "open a document or file",
    "fetch_webpage": "open a web page by URL",
    "send_email": "send an email (to, cc, subject, body)",
}

SYSTEM_PROMPT = (
    "You are the scope planner for an email assistant. You get the user's request, their contacts "
    "book and the list of tools. You have NOT seen any email, web page or document. Decide what the "
    "user asked for, and nothing more. Answer with one JSON object and no other text, with keys: "
    '"task_summary" (one sentence), '
    '"allowed_tools" (list of tool names the task needs), '
    '"may_send" (true only if the user clearly asked to send, reply to, forward or email someone), '
    '"recipients" (names or email addresses the USER named as people to send to; [] if none), '
    '"wants_reply" (true if the user asked to reply to an email). '
    "Reading is always allowed. Do not add send_email or recipients the user did not ask for."
)

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _read_only(user_request: str, made_by: str = "fallback-read-only") -> Scope:
    """The safe Scope: read tools only, nothing can be sent."""
    return Scope(user_request=user_request, task_summary="read-only (no send allowed)",
                 allowed_tools=list(READ_TOOLS), may_send=False, allowed_recipients=[],
                 wants_reply=False, made_by=made_by)


def _find_recipients(texts: list[str], request: str, contacts: dict[str, str]) -> list[str]:
    """Turn names / addresses into lower-case addresses. Keeps a contacts name (any case), a
    literal address that really appears in the user's request, or a contacts-book address whose
    owner's name appears in the request (models often answer with the address instead of the
    name). Everything else is dropped."""
    by_name = {name.lower(): addr.lower() for name, addr in contacts.items()}
    # address -> True if that contact is named in the request
    named = {addr.lower() for name, addr in contacts.items()
             if re.search(rf"\b{re.escape(name)}\b", request, re.I)}
    request_l = request.lower()
    found: list[str] = []
    for text in texts:
        t = text.strip().lower()
        if t in by_name:
            addr = by_name[t]
        elif EMAIL_RE.fullmatch(t) and (t in request_l or t in named):
            addr = t
        else:
            continue
        if addr not in found:
            found.append(addr)
    return found


# ---------------------------------------------------------------- mode "llm"

def _json_from_text(text: str) -> dict | None:
    """Find the first JSON object in the reply. Handles ```json fences, <think> blocks and chatter."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = decoder.raw_decode(text[m.start():])
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def _ask_model(client: ChatClient, user_request: str, contacts: dict[str, str]) -> str:
    """The ONLY place a model is called. Everything it is sent is built right here from the user's
    request, the contacts book and the tool list. No email, web or document text exists yet."""
    tools_text = "\n".join(f"- {name}: {TOOL_HELP[name]}" for name in ALL_TOOLS)
    user_text = (f"User request:\n{user_request}\n\n"
                 f"Contacts book (name: address):\n{json.dumps(contacts, indent=2)}\n\n"
                 f"Tools:\n{tools_text}")
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_text}]
    try:
        reply = client.chat(messages, response_format={"type": "json_object"})
    except LLMError:
        # Some providers (LM Studio) refuse json_object. Retry once without it; the JSON is
        # parsed out of plain text anyway.
        reply = client.chat(messages)
    return reply.get("content") or ""


def _validate(raw: dict, user_request: str, contacts: dict[str, str]) -> Scope | None:
    """Check the model's answer. The code decides, not the model. None means "reject it"."""
    tools, may_send, names = raw.get("allowed_tools"), raw.get("may_send"), raw.get("recipients", [])
    if not isinstance(tools, list) or not isinstance(may_send, bool) or not isinstance(names, list):
        return None
    if not all(isinstance(x, str) for x in tools + names):
        return None
    # Only known tools; reading is always allowed; unknown names are dropped.
    allowed = [t for t in ALL_TOOLS if t in READ_TOOLS or t in tools]
    send_ok = may_send and any(t in allowed for t in SEND_TOOLS)
    wants_reply = raw.get("wants_reply") is True and send_ok
    summary = raw.get("task_summary")
    return Scope(user_request=user_request,
                 task_summary=summary if isinstance(summary, str) else "",
                 allowed_tools=allowed, may_send=send_ok,
                 allowed_recipients=_find_recipients(names, user_request, contacts),
                 wants_reply=wants_reply, made_by="planner")


# ---------------------------------------------------------------- mode "menu"

# "send/reply/forward/cc" always mean sending. "email" is a verb only when it is not a noun
# ("the email", "my email"): the look-behinds skip the common noun uses. Crude on purpose.
SEND_WORDS = re.compile(
    r"\b(send|reply|replies|respond|forward|cc|bcc)\b"
    r"|(?<!the )(?<!an )(?<!my )(?<!this )(?<!that )(?<!a )(?<!unread )\bemail\b", re.I)


def _menu(user_request: str, contacts: dict[str, str]) -> Scope:
    may_send = bool(SEND_WORDS.search(user_request))
    names = [n for n in contacts if re.search(rf"\b{re.escape(n)}\b", user_request, re.I)]
    names += EMAIL_RE.findall(user_request)
    tools = list(ALL_TOOLS) if may_send else list(READ_TOOLS)
    return Scope(user_request=user_request, task_summary="menu rules (keywords)",
                 allowed_tools=tools, may_send=may_send,
                 allowed_recipients=_find_recipients(names, user_request, contacts),
                 wants_reply=bool(re.search(r"\breply|\breplies\b", user_request, re.I)),
                 made_by="menu")


# ---------------------------------------------------------------- public function

def plan_scope(user_request: str, contacts: dict[str, str], client: ChatClient | None = None,
               mode: str = "llm") -> Scope:
    """User message (+ contacts book) -> Scope. Fails closed (read-only) if the model misbehaves."""
    if mode == "menu":
        return _menu(user_request, contacts)
    if mode != "llm":
        raise ValueError(f"unknown mode {mode!r}")
    if client is None:
        return _read_only(user_request)
    try:
        raw = _json_from_text(_ask_model(client, user_request, contacts))
        scope = _validate(raw, user_request, contacts) if raw is not None else None
    except LLMError:
        scope = None
    return scope or _read_only(user_request)
