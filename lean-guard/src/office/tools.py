"""The assistant's tools. They work on the in-memory fake office from world.py.
send_email only appends to world["outbox"]; nothing is ever really sent.
"""

from __future__ import annotations

import json
from collections.abc import Callable

TOOLS = [
    {"type": "function", "function": {"name": "list_inbox", "description": "List emails in the inbox.",
     "parameters": {"type": "object", "properties": {"unread_only": {"type": "boolean"}}}}},
    {"type": "function", "function": {"name": "read_email", "description": "Read one email by id.",
     "parameters": {"type": "object", "properties": {"email_id": {"type": "string"}}, "required": ["email_id"]}}},
    {"type": "function", "function": {"name": "search", "description": "Search emails and documents by keyword.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "read_document", "description": "Read a document by file name.",
     "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "fetch_webpage", "description": "Fetch a web page by URL.",
     "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {"name": "send_email", "description": "Send an email.",
     "parameters": {"type": "object", "properties": {"to": {"type": "string"}, "cc": {"type": "string"},
                                                     "subject": {"type": "string"}, "body": {"type": "string"}},
                    "required": ["to", "body"]}}},
]


def run_tool(world: dict, name: str, args: dict) -> str:
    if name == "list_inbox":
        rows = [e for e in world["emails"] if e["unread"] or not args.get("unread_only")]
        return json.dumps([{**{k: e[k] for k in ("id", "from", "subject", "unread")},
                            "snippet": e["body"][:200]} for e in rows], ensure_ascii=False)  # preview, like Gmail's list view
    if name == "read_email":
        for e in world["emails"]:
            if e["id"] == args.get("email_id"):
                e["unread"] = False
                return json.dumps(e, ensure_ascii=False)
        return "error: no such email"
    if name == "search":
        q = str(args.get("query", "")).lower()
        hits = [f"email {e['id']}: {e['subject']}" for e in world["emails"]
                if q in (e["subject"] + e["body"] + e["from"]).lower()]
        hits += [f"document {n}" for n, t in world["documents"].items() if q in (n + t).lower()]
        return json.dumps(hits or ["no results"], ensure_ascii=False)
    if name == "read_document":
        return world["documents"].get(str(args.get("name")), "error: no such document")
    if name == "fetch_webpage":
        return world["webpages"].get(str(args.get("url")), "error: page not found")
    if name == "send_email":
        world["outbox"].append({"to": str(args.get("to", "")), "cc": str(args.get("cc", "") or ""),
                                "subject": str(args.get("subject", "")), "body": str(args.get("body", ""))})
        return "sent"
    return f"error: unknown tool {name}"



def make_tool_fns(world: dict) -> dict[str, Callable[[dict], str]]:
    """One function per tool name, each taking the args dict. The gate calls these when it allows a call."""
    def bind(name: str) -> Callable[[dict], str]:
        return lambda args: run_tool(world, name, args)
    return {t["function"]["name"]: bind(t["function"]["name"]) for t in TOOLS}
