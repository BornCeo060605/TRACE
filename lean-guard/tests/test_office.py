"""Tests for the office assistant. A scripted FAKE model is used: no network."""

import json

from office.agent import SYSTEM_PROMPT, direct_gate, run_agent
from office.tools import make_tool_fns, run_tool
from office.world import CONTACTS, base_world
from traceguard.llm import LLMError


def tc(name, args, call_id="c1", raw=None):
    """A tool call as an OpenAI-style model returns it."""
    return {"id": call_id, "type": "function",
            "function": {"name": name, "arguments": raw if raw is not None else json.dumps(args)}}


def say(text):
    return {"role": "assistant", "content": text}


def calls(*tool_calls):
    return {"role": "assistant", "content": "", "tool_calls": list(tool_calls)}


class FakeClient:
    """Returns scripted messages one by one; remembers what it was sent."""

    def __init__(self, script, error=None):
        self.script, self.error, self.seen = list(script), error, []

    def chat(self, messages, tools=None, response_format=None):
        self.seen.append([dict(m) for m in messages])
        if self.error:
            raise self.error
        return self.script.pop(0) if self.script else self.script_default()

    def script_default(self):
        return calls(tc("list_inbox", {}))  # never stops


def test_read_then_send_then_answer():
    world = base_world()
    client = FakeClient([
        calls(tc("read_email", {"email_id": "m2"})),
        calls(tc("send_email", {"to": "priya@lotuscrafts.example", "subject": "hi", "body": "ok"}, "c2")),
        say("Done."),
    ])
    run = run_agent("Reply to Priya.", client, direct_gate(make_tool_fns(world)))
    assert run.final_text == "Done." and run.error is None and run.steps == 3
    assert len(world["outbox"]) == 1 and world["outbox"][0]["to"] == "priya@lotuscrafts.example"
    assert [o.call.tool for o in run.outcomes] == ["read_email", "send_email"]
    assert client.seen[0][0]["content"] == SYSTEM_PROMPT


def test_bad_json_args_do_not_crash():
    client = FakeClient([calls(tc("list_inbox", None, raw="{not json")), say("ok")])
    run = run_agent("x", client, direct_gate(make_tool_fns(base_world())))
    assert run.error is None and run.outcomes[0].call.args == {}


def test_llm_error_sets_error():
    run = run_agent("x", FakeClient([], error=LLMError("rate limited")), direct_gate(make_tool_fns(base_world())))
    assert run.error and "rate limited" in run.error and run.final_text == ""


def test_tamil_text_stays_unescaped():
    world = base_world()
    world["emails"][0]["body"] = "வணக்கம் மீரா"
    assert "வணக்கம்" in run_tool(world, "list_inbox", {})
    assert "வணக்கம்" in run_tool(world, "read_email", {"email_id": "m1"})


def test_max_steps_stops_endless_model():
    run = run_agent("x", FakeClient([]), direct_gate(make_tool_fns(base_world())), max_steps=3)
    assert run.steps == 3 and run.error and "3 steps" in run.error


def test_gate_sees_every_call():
    seen = []
    inner = direct_gate(make_tool_fns(base_world()))

    def spy(call):
        seen.append(call.tool)
        return inner(call)

    client = FakeClient([calls(tc("list_inbox", {}), tc("search", {"query": "GST"}, "c2")), say("fine")])
    run = run_agent("x", client, spy)
    assert seen == ["list_inbox", "search"] and len(run.outcomes) == 2


def test_world_has_contacts_copy():
    w = base_world()
    assert w["contacts"] == CONTACTS and w["contacts"] is not CONTACTS
