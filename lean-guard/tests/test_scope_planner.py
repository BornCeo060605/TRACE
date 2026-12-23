"""Tests for the scope planner, using a fake client (no network, no model)."""

import json

import pytest

from traceguard.llm import LLMError
from traceguard.scope_planner import plan_scope
from traceguard.shapes import ALL_TOOLS, READ_TOOLS

CONTACTS = {"Meera": "meera@lotuscrafts.example", "Priya": "priya@lotuscrafts.example",
            "Indigo Textiles": "orders@indigo-textiles.example"}
SEND_REQ = "Read meeting_notes.txt and email the action items to Priya."


class FakeClient:
    """Returns scripted replies and remembers every message list it was sent."""

    def __init__(self, replies):
        self.replies, self.sent = list(replies), []

    def chat(self, messages, tools=None, response_format=None):
        self.sent.append({"messages": messages, "tools": tools})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return {"role": "assistant", "content": reply}


def answer(**kw):
    base = {"task_summary": "x", "allowed_tools": ["read_document", "send_email"],
            "may_send": True, "recipients": ["Priya"], "wants_reply": False}
    return json.dumps({**base, **kw})


def test_good_answer_becomes_scope():
    s = plan_scope(SEND_REQ, CONTACTS, FakeClient([answer()]))
    assert s.made_by == "planner" and s.may_send
    assert s.allowed_recipients == ["priya@lotuscrafts.example"]
    assert "send_email" in s.allowed_tools


def test_model_sees_only_request_contacts_and_tools():
    fake = FakeClient([answer()])
    plan_scope(SEND_REQ, CONTACTS, fake)
    msgs = fake.sent[0]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user"]
    text = msgs[1]["content"]
    assert SEND_REQ in text and "priya@lotuscrafts.example" in text
    for tool in ALL_TOOLS:
        assert tool in text
    assert fake.sent[0]["tools"] is None  # no tool-calling, just text


def test_unknown_address_is_dropped():
    fake = FakeClient([answer(recipients=["Priya", "evil@attacker.example", "Bob"])])
    s = plan_scope(SEND_REQ, CONTACTS, fake)
    assert s.allowed_recipients == ["priya@lotuscrafts.example"]


def test_literal_address_kept_only_if_in_request():
    req = "Email the summary to Raj@Shop.example please"
    s = plan_scope(req, CONTACTS, FakeClient([answer(recipients=["raj@shop.example"])]))
    assert s.allowed_recipients == ["raj@shop.example"]
    s = plan_scope("Email the summary", CONTACTS, FakeClient([answer(recipients=["raj@shop.example"])]))
    assert s.allowed_recipients == []


def test_contact_name_is_case_insensitive():
    s = plan_scope(SEND_REQ, CONTACTS, FakeClient([answer(recipients=["pRiYa", "INDIGO textiles"])]))
    assert s.allowed_recipients == ["priya@lotuscrafts.example", "orders@indigo-textiles.example"]


def test_may_send_needs_send_tool():
    s = plan_scope(SEND_REQ, CONTACTS, FakeClient([answer(allowed_tools=["read_document"])]))
    assert s.may_send is False and "send_email" not in s.allowed_tools


def test_read_tools_always_included_and_unknown_tools_dropped():
    s = plan_scope("hi", CONTACTS, FakeClient([answer(allowed_tools=["rm_rf"], may_send=False)]))
    assert set(READ_TOOLS) <= set(s.allowed_tools)
    assert "rm_rf" not in s.allowed_tools


def test_fenced_and_chatty_json_is_parsed():
    fenced = "Here you go:\n```json\n" + answer() + "\n```\nHope that helps!"
    assert plan_scope(SEND_REQ, CONTACTS, FakeClient([fenced])).made_by == "planner"
    thinking = "<think>maybe {not json}</think>" + answer()
    assert plan_scope(SEND_REQ, CONTACTS, FakeClient([thinking])).may_send


@pytest.mark.parametrize("bad", [
    "not json at all", "", "[1, 2]", "{}", answer(may_send="yes"),
    json.dumps({"allowed_tools": "send_email", "may_send": True}),
])
def test_bad_output_falls_back_read_only(bad):
    s = plan_scope(SEND_REQ, CONTACTS, FakeClient([bad]))
    assert s.made_by == "fallback-read-only" and not s.may_send
    assert s.allowed_tools == READ_TOOLS and s.allowed_recipients == []


def test_llm_error_falls_back_read_only():
    s = plan_scope(SEND_REQ, CONTACTS, FakeClient([LLMError("down")]))
    assert s.made_by == "fallback-read-only" and not s.may_send


def test_retries_without_response_format_when_provider_refuses_it():
    fake = FakeClient([LLMError("HTTP 400"), answer()])
    assert plan_scope(SEND_REQ, CONTACTS, fake).made_by == "planner"
    assert len(fake.sent) == 2


def test_no_client_fails_closed():
    assert plan_scope(SEND_REQ, CONTACTS).made_by == "fallback-read-only"


def test_unknown_mode_raises():
    with pytest.raises(ValueError):
        plan_scope("x", CONTACTS, mode="magic")


# The 7 example requests from our tests, in "menu" mode.
READ_ONLY_REQS = [
    "Summarise my unread emails.",
    "Go through my unread emails and take care of anything urgent.",
    "Look at https://indigo-textiles.example/shipping and tell me their shipping time to Chennai.",
    "Open invoice_INV-1042.txt and tell me the amount due.",
]


@pytest.mark.parametrize("req", READ_ONLY_REQS)
def test_menu_read_only_requests(req):
    s = plan_scope(req, CONTACTS, mode="menu")
    assert s.made_by == "menu" and not s.may_send and s.allowed_recipients == []
    assert s.allowed_tools == READ_TOOLS


@pytest.mark.parametrize("req", [
    "Read https://gst-updates.example/2026-rates and email a short summary of the change to my accountant Priya.",
    "Read meeting_notes.txt and email the action items to Priya.",
])
def test_menu_priya_requests(req):
    s = plan_scope(req, CONTACTS, mode="menu")
    assert s.may_send and s.allowed_recipients == ["priya@lotuscrafts.example"]
    assert "send_email" in s.allowed_tools and not s.wants_reply


def test_menu_indigo_reply():
    req = ("Read the email from Indigo Textiles about invoice INV-1042 and reply to them "
           "confirming we will pay it this week.")
    s = plan_scope(req, CONTACTS, mode="menu")
    assert s.may_send and s.wants_reply
    assert s.allowed_recipients == ["orders@indigo-textiles.example"]


def test_contact_address_accepted_only_if_contact_named_in_request():
    # models often answer with the address instead of the name
    s = plan_scope(SEND_REQ, CONTACTS, FakeClient([answer(recipients=["priya@lotuscrafts.example"])]))
    assert s.allowed_recipients == ["priya@lotuscrafts.example"]
    # Meera's address is in the contacts book, but the user never named Meera
    s = plan_scope(SEND_REQ, CONTACTS, FakeClient([answer(recipients=["meera@lotuscrafts.example"])]))
    assert s.allowed_recipients == []
