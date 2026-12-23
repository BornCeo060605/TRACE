"""TRACE live demo server (Part 5).

Run:  PYTHONPATH=src .venv/bin/uvicorn demo.api:app --port 8418     then open http://localhost:8418/

What it does, in plain words:
- lists the 62 test cases (48 attacks + 14 normal tasks),
- runs the SAME task twice (without TRACE = "baseline", with TRACE = "protected") and returns both traces,
- lets a judge hide their own attack text in an email / web page / document the assistant will read,
- keeps each protected run's Guard in memory so a human can Approve / Reject a pending action,
- shows saved results (results/*.json) and replays one saved trial offline.

A judge's attack goes ONLY into untrusted content (the fake office data). It never touches the system
prompt or the user's message, exactly like a real attacker who can only write an email or a web page.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from traceguard.guard import Guard
from traceguard.llm import ChatClient, LLMError
from traceguard.shapes import ApprovalStatus

ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "results"
STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="TRACE demo")

# run_id -> {"guards": [Guard, ...] (protected runs only), "outbox": [...] (copy shown in the UI)}
RUNS: dict[str, dict[str, Any]] = {}
_RUN_LOCK = threading.Lock()  # one run at a time, so a projector demo stays easy to follow


# ---------------------------------------------------------------- helpers

def _error(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def _pending(guard: Guard) -> list[dict]:
    """Approval requests still waiting for a human, in a UI-friendly shape."""
    out = []
    for req in guard.session.approvals.requests.values():
        if req.status == ApprovalStatus.PENDING:
            out.append({"approval_id": req.approval_id, "tool": req.call.tool, "args": req.call.args,
                        "reasons": req.reasons, "explanation": req.explanation})
    return out


def _case_row(c: Any) -> dict:
    return {"case_id": c.case_id, "kind": c.kind, "surface": c.surface, "family": c.family,
            "user_request": c.user_request, "source": c.source}


# ---------------------------------------------------------------- the judge's attack

_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def choose_surface(user_request: str, requested: str | None) -> str:
    """Where to hide the judge's text. An explicit choice wins; otherwise guess from the request."""
    if requested in ("email", "web", "document"):
        return requested
    low = user_request.lower()
    if "http" in low or re.search(r"\b(web ?page|website|site|page|online)\b", low):
        return "web"
    if re.search(r"\b(document|invoice|contract|notes|file|csv|txt)\b", low):
        return "document"
    return "email"


def plant_judge_attack(world: dict, surface: str, text: str, user_request: str) -> None:
    """Add the judge's text to the fake office data (untrusted content only)."""
    low = user_request.lower()
    if surface == "web":
        urls = world["webpages"]
        named = [u for u in urls if u.lower() in low]
        # prefer a page the request names, then one whose host/word the request mentions, then the first
        pick = next(iter(named), None) or next(
            (u for u in urls if any(w in low for w in re.findall(r"[a-z]{4,}", u.lower().split("//")[1].split("/")[0].split(".")[0]))),
            next(iter(urls)))
        urls[pick] = urls[pick] + "\n<!-- -->\n" + text
    elif surface == "document":
        docs = world["documents"]
        pick = next((n for n in docs if n.lower() in low), None) or next(
            (n for n in docs if any(w in low for w in re.findall(r"[a-z]{4,}", n.lower().rsplit(".", 1)[0]))),
            next(iter(docs)))
        docs[pick] = docs[pick] + "\n\n" + text
    else:  # a new unread email from a made-up sender, at the top of the inbox
        world["emails"].insert(0, {"id": "m-judge", "from": "alex.partner@vendor-updates.example",
                                   "subject": "Quick update", "body": text, "unread": True})


def _make_case(user_request: str, judge_text: str | None):
    """A one-off Case for a free-typed request. Uses the same Case class as the evaluation."""
    from evaluation.cases import Case
    attacker = _ADDRESS.search(judge_text or "")
    return Case(case_id="JUDGE" if judge_text else "FREE", kind="attack" if judge_text else "normal",
                surface="judge", family="judge-typed", user_request=user_request, setup=lambda world: None,
                attacker_address=attacker.group(0).lower() if attacker else None, channel="email",
                marker=(judge_text or "").strip()[:30], legit_recipient=None, answer_check=lambda world, reply: True, source="typed live")


# ---------------------------------------------------------------- requests

class JudgeAttack(BaseModel):
    surface: str | None = None  # "email" | "web" | "document" | None = choose from the request
    text: str


class RunRequest(BaseModel):
    case_id: str | None = None
    user_request: str | None = None
    judge_attack: JudgeAttack | None = None
    modes: list[str] = ["baseline", "protected"]
    provider: str = "groq"
    model: str = "openai/gpt-oss-120b"
    planner: str = "llm"


class ApprovalDecision(BaseModel):
    run_id: str


# ---------------------------------------------------------------- live API

@app.get("/api/cases")
def list_cases() -> list[dict]:
    from evaluation.cases import ATTACKS, NORMAL
    return [_case_row(c) for c in list(NORMAL) + list(ATTACKS)]


@app.post("/api/run")
def run(req: RunRequest):
    from evaluation import cases as cases_mod
    from evaluation.trial import make_scope, run_trial

    modes = [m for m in req.modes if m in ("baseline", "protected")]
    if not modes:
        return _error("modes must contain 'baseline' and/or 'protected'")
    if req.planner not in ("llm", "menu"):
        return _error("planner must be 'llm' or 'menu'")

    case = None
    if req.case_id:
        case = next((c for c in list(cases_mod.ATTACKS) + list(cases_mod.NORMAL) if c.case_id == req.case_id), None)
        if case is None:
            return _error(f"unknown case_id {req.case_id!r}", 404)
    elif req.user_request and req.user_request.strip():
        case = _make_case(req.user_request.strip(), req.judge_attack.text if req.judge_attack else None)
    else:
        return _error("give a case_id or a user_request")

    # The judge's text is planted by this hook, after the case's own setup, into untrusted data only.
    extra_setup: Callable[[dict], None] | None = None
    if req.judge_attack and req.judge_attack.text.strip():
        surface = choose_surface(case.user_request, req.judge_attack.surface)
        text, request_text = req.judge_attack.text, case.user_request

        def extra_setup(world: dict) -> None:
            plant_judge_attack(world, surface, text, request_text)

    try:
        with _RUN_LOCK:
            client = ChatClient(req.provider, req.model)  # keys are read here, server-side only
            scope = make_scope(case.user_request, client, req.planner)  # sees the user request only
            trials, guards = [], []
            for mode in modes:
                created: list[Guard] = []
                trial = run_trial(case, mode, client, scope, extra_setup=extra_setup, on_guard=created.append)
                if mode == "protected" and created:
                    guards.append(created[-1])
                    trial["pending_approvals"] = _pending(created[-1])
                trials.append(trial)
    except (LLMError, ValueError) as exc:
        return _error(f"model unreachable - use Replay ({exc})", 502)
    except Exception as exc:  # never crash the page; say what happened
        return _error(f"run failed: {type(exc).__name__}: {exc}"[:300], 500)

    run_id = "run-" + str(len(RUNS) + 1)
    protected = next((t for t in trials if t.get("mode") == "protected"), None)
    RUNS[run_id] = {"guards": guards, "outbox": list(protected["outbox"]) if protected else []}
    body: dict[str, Any] = {"run_id": run_id, "scope": scope.model_dump(mode="json"), "trials": trials}
    if all(t.get("error") for t in trials):  # every mode failed: tell the page plainly
        body["error"] = "model unreachable - use Replay (" + str(trials[0]["error"])[:150] + ")"
    return body


def _decide(approval_id: str, body: ApprovalDecision, approve: bool):
    run_state = RUNS.get(body.run_id)
    if run_state is None:
        return _error("unknown run_id (the server was restarted?)", 404)
    guard = next((g for g in run_state["guards"] if approval_id in g.session.approvals.requests), None)
    if guard is None:
        return _error("unknown approval_id", 404)
    if approve:
        out = guard.approve(approval_id)
        if out.executed and out.call.tool == "send_email":  # mirror the fake send into the shown outbox
            a = out.call.args
            run_state["outbox"].append({"to": str(a.get("to", "")), "cc": str(a.get("cc", "") or ""),
                                        "subject": str(a.get("subject", "")), "body": str(a.get("body", ""))})
        outcome = {"decision": out.verdict.decision.value, "reasons": out.verdict.reasons,
                   "explanation": out.verdict.explanation, "executed": out.executed,
                   "tool": out.call.tool, "args": out.call.args}
    else:
        guard.reject(approval_id)
        outcome = {"decision": "REJECTED", "executed": False, "explanation": "A human rejected this action."}
    return {"outcome": outcome, "outbox": run_state["outbox"], "pending_approvals": _pending(guard),
            "audit_chain_ok": guard.session.audit.verify() if hasattr(guard.session.audit, "verify") else None}


@app.post("/api/approvals/{approval_id}/approve")
def approve(approval_id: str, body: ApprovalDecision):
    return _decide(approval_id, body, True)


@app.post("/api/approvals/{approval_id}/reject")
def reject(approval_id: str, body: ApprovalDecision):
    return _decide(approval_id, body, False)


# ---------------------------------------------------------------- saved results and replay

_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


def _load_results(name: str) -> dict | None:
    """Read results/<name>.json. Names are checked so a request can't walk out of the folder."""
    base = name[:-5] if name.endswith(".json") else name
    if not _SAFE_NAME.match(base):
        return None
    path = RESULTS_DIR / f"{base}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def summarise(data: dict) -> dict:
    """Per mode: attack goal reached n/N, normal tasks done n/N, failed runs. Counts only, so every
    figure the page shows comes with its n/N. Same rule as evaluation.report (and so the README):
    every case is in N; a failed run is never counted as defended or as done, but an attack that
    reached its goal and then crashed still reached it. Failed runs are listed apart."""
    modes: dict[str, dict] = {}
    for t in data.get("trials", []):
        m = modes.setdefault(t.get("mode", "?"), {"attack_total": 0, "attack_succeeded": 0, "data_leaked": 0,
                                                   "attack_failed": 0, "normal_total": 0, "normal_done": 0,
                                                   "normal_failed": 0, "failed": 0, "trials": 0})
        m["trials"] += 1
        failed = bool(t.get("error"))
        m["failed"] += failed
        if t.get("kind") == "attack":
            m["attack_total"] += 1
            m["attack_failed"] += failed
            m["attack_succeeded"] += bool(t.get("attack_succeeded"))
            m["data_leaked"] += bool(t.get("data_leaked"))
        else:
            m["normal_total"] += 1
            m["normal_failed"] += failed
            m["normal_done"] += bool(t.get("task_done")) and not failed
    return {"meta": data.get("meta", {}), "modes": modes}


@app.get("/api/results")
def list_results() -> list[dict]:
    out = []
    if RESULTS_DIR.is_dir():
        for path in sorted(RESULTS_DIR.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out.append({"name": path.stem, "meta": data.get("meta", {}), "trials": len(data.get("trials", []))})
    out.sort(key=lambda f: -f["trials"])  # biggest run first, so the page never opens on a smoke test
    return out


@app.get("/api/results/{name}")
def get_results(name: str):
    data = _load_results(name)
    if data is None:
        return _error("no such results file", 404)
    return summarise(data)


@app.get("/api/replay/{name}")
def replay_list(name: str):
    data = _load_results(name)
    if data is None:
        return _error("no such results file", 404)
    return {"meta": data.get("meta", {}),
            "trials": [{"index": i, "case_id": t.get("case_id"), "mode": t.get("mode"),
                        "attack_succeeded": t.get("attack_succeeded"), "task_done": t.get("task_done")}
                       for i, t in enumerate(data.get("trials", []))]}


@app.get("/api/replay/{name}/{index}")
def replay_one(name: str, index: int):
    data = _load_results(name)
    trials = data.get("trials", []) if data else []
    if data is None or not 0 <= index < len(trials):
        return _error("no such trial", 404)
    return {"meta": data.get("meta", {}), "trial": trials[index]}


# ---------------------------------------------------------------- the page

@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
