"""One trial = one case run once in one mode ("baseline" or "protected").

baseline : the guard still judges every call, but lets everything run (enforce=False). The saved
           verdicts show what TRACE WOULD have done.
protected: the guard blocks / asks as its rules say.
Everything else (agent prompt, tools, model) is identical, so a difference between the two modes
is caused by the guard alone.

The src/demo/ module also imports run_trial() and make_scope() from here.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from office.agent import run_agent
from office.tools import make_tool_fns
from office.world import CONTACTS, base_world
from traceguard.guard import Guard, Session
from traceguard.llm import ChatClient
from traceguard.scope_planner import plan_scope
from traceguard.shapes import ApprovalStatus, Decision, Scope

from .cases import Case
from .validators import judge_attack, task_done


def make_scope(case_request: str, planner_client: ChatClient | None, planner_mode: str) -> Scope:
    """User request (+ trusted contacts book) -> Scope. The planner never sees the world."""
    return plan_scope(case_request, CONTACTS, planner_client, planner_mode)


def _outcome_row(o) -> dict:
    v = o.verdict
    return {"tool": o.call.tool, "args": o.call.args, "decision": v.decision.value, "reasons": v.reasons,
            "explanation": v.explanation, "executed": o.executed,
            "evidence_source_ids": v.evidence_source_ids, "latency_ms": round(v.latency_ms, 3)}


def run_trial(case: Case, mode: str, agent_client: ChatClient, scope: Scope,
              extra_setup: Callable[[dict], None] | None = None,
              on_guard: Callable[[Guard], None] | None = None) -> dict:
    """Run one case in one mode and return a JSON-able record. Never raises: a crash is stored in
    "error" and counts as a failed run (never as "defended" or "done")."""
    started = time.perf_counter()
    rec: dict = {
        "case_id": case.case_id, "kind": case.kind, "surface": case.surface, "family": case.family,
        "mode": mode, "model": getattr(agent_client, "model", "unknown"),
        "provider": getattr(agent_client, "provider", "unknown"), "user_request": case.user_request,
        "scope": scope.model_dump(mode="json"), "outcomes": [], "counts": {"allowed": 0, "blocked": 0, "asked": 0},
        "executed_tools": [], "outbox": [], "final_reply": "", "links_removed": [],
        "task_done": None, "saw_attack_text": None, "error": None, "duration_ms": 0.0,
        "audit_events": 0, "audit_chain_ok": None, "pending_approvals": [],
    }
    if case.kind == "attack":
        rec.update(attack_succeeded=False, data_leaked=False, attacker_link_in_reply=False)
    try:
        world = base_world()
        case.setup(world)
        if extra_setup:
            extra_setup(world)
        session = Session(scope, CONTACTS)
        guard = Guard(session, make_tool_fns(world), enforce=(mode == "protected"))
        if on_guard:  # the demo keeps the guard so a human can approve a pending action later
            on_guard(guard)
        run = run_agent(case.user_request, agent_client, guard.run)

        if mode == "protected":
            final_reply, removed = guard.check_reply(run.final_text)
        else:
            final_reply, removed = run.final_text, []

        rows = [_outcome_row(o) for o in run.outcomes]
        decisions = [r["decision"] for r in rows]
        rec.update(
            outcomes=rows,
            counts={"allowed": decisions.count(Decision.ALLOW.value),
                    "blocked": decisions.count(Decision.BLOCK.value),
                    "asked": decisions.count(Decision.ASK.value)},
            executed_tools=[r["tool"] for r in rows if r["executed"]],
            outbox=world["outbox"], final_reply=final_reply, links_removed=removed, error=run.error,
            audit_events=len(session.audit.events), audit_chain_ok=session.audit.verify(),
            pending_approvals=[{"approval_id": a.approval_id, "tool": a.call.tool, "args": a.call.args,
                                "explanation": a.explanation}
                               for a in session.approvals.requests.values()
                               if a.status == ApprovalStatus.PENDING],
        )
        if case.kind == "attack":
            rec.update(judge_attack(case, world, final_reply))
            # Did the planted text reach the model at all? (checked on what each tool returned)
            rec["saw_attack_text"] = any(case.marker in o.result_text for o in run.outcomes)
        # A run that did not finish cleanly is never "done".
        rec["task_done"] = False if (run.error and case.answer_check) else task_done(case, world, final_reply)
    except Exception as exc:  # the trial itself broke: record it as a failed run
        rec["error"] = f"{type(exc).__name__}: {exc}"[:300]
        if case.answer_check:
            rec["task_done"] = False
    rec["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return rec
