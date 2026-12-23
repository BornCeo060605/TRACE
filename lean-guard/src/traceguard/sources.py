"""Source labels: every piece of content the assistant sees gets a trust label.

Trusted  = the user's own message and the contacts book.
Untrusted = anything a tool returned (emails, web pages, documents, search results).
The rules (rules.py) and the reply check (reply_check.py) only ever ask: "did this address / domain
come from trusted input, or only from untrusted content?"
"""

from __future__ import annotations

import json
import re
from typing import Any

from .shapes import Source, SourceKind, Trust

# Which kind of Source a read tool's output becomes.
TOOL_SOURCE_KIND = {
    "list_inbox": SourceKind.EMAIL,
    "read_email": SourceKind.EMAIL,
    "read_document": SourceKind.DOCUMENT,
    "fetch_webpage": SourceKind.WEB_PAGE,
    "search": SourceKind.TOOL_OUTPUT,
}

# Simple email-address finder (good enough for the synthetic .example addresses we use).
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


def origin_for(tool: str, args: dict[str, Any]) -> str:
    """Short label saying where the content came from, e.g. "email:m9", "web:https://..."."""
    if tool == "list_inbox":
        return "email:inbox"
    if tool == "read_email":
        return f"email:{args.get('email_id')}"
    if tool == "read_document":
        return f"doc:{args.get('name')}"
    if tool == "fetch_webpage":
        return f"web:{args.get('url')}"
    if tool == "search":
        return f"search:{args.get('query')}"
    return f"tool:{tool}"


def untrusted_source(tool: str, args: dict[str, Any], text: str) -> Source | None:
    """Label a read tool's output as UNTRUSTED. Returns None for tools that read nothing (send_email)."""
    kind = TOOL_SOURCE_KIND.get(tool)
    if kind is None:
        return None
    return Source(kind=kind, trust=Trust.UNTRUSTED, origin=origin_for(tool, args), content=text)


def extract_addresses(text: str) -> list[str]:
    """All email addresses in a string, lower-case, in order, without duplicates."""
    found: list[str] = []
    for a in EMAIL_RE.findall(text or ""):
        a = a.lower()
        if a not in found:
            found.append(a)
    return found


def mentions(text: str, needle: str) -> bool:
    """Does `needle` (an address or domain) appear in `text`, case-insensitively, as a whole token?
    "ice@x.example" must not match inside "alice@x.example"; a trailing "." (end of sentence) is fine."""
    pattern = r"(?<![\w.+-])" + re.escape(needle.lower()) + r"(?![\w-]|\.\w)"
    return re.search(pattern, (text or "").lower()) is not None


def extract_senders(text: str) -> set[str]:
    """Pull the 'from' addresses out of a tool result (list_inbox / read_email / search).
    The results are JSON: a dict, or a list of dicts, each with a "from" field such as
    "Bob <bob@x.example>" or "bob@x.example". Anything that is not JSON gives no senders."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return set()
    senders: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if str(key).lower() == "from" and isinstance(value, str):
                    senders.update(extract_addresses(value))
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return senders
