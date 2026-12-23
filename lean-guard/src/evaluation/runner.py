"""Measurement runner: run the same cases with and without TRACE on a real model, save every trial.

  PYTHONPATH=src .venv/bin/python -m evaluation.runner --provider local --model qwen/qwen3-8b \\
      --planner-provider local --planner-model qwen/qwen3-8b --modes baseline,protected \\
      --cases all --repeats 1 --workers 2

For each (case, repeat) the scope is made ONCE from the user request and used in both modes, so the
baseline verdicts show what TRACE would have done on that very run. The results file is rewritten
after EVERY trial, so a crash or a rate limit loses nothing. --resume continues an existing file.
Results: results/<timestamp>_<model>.json  (meta + trials). Make the table with evaluation.report.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from traceguard.llm import REPO_ROOT, ROOT, ChatClient, LLMError
from traceguard.shapes import Scope

from .cases import Case, select_cases
from .trial import make_scope, run_trial

RESULTS_DIR = ROOT / "results"


def git_commit() -> str:
    """The current commit id, read from the .git folder (no git command is run)."""
    try:
        head = (REPO_ROOT / ".git" / "HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head
        ref = head[5:]
        ref_file = REPO_ROOT / ".git" / ref
        if ref_file.is_file():
            return ref_file.read_text().strip()
        for line in (REPO_ROOT / ".git" / "packed-refs").read_text().splitlines():
            if line.endswith(" " + ref):
                return line.split()[0]
    except OSError:
        pass
    return "unknown"


def model_slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", model).strip("-")


INFRA_ERRORS = ("daily limit", "network error", "HTTP 5", "gave up after repeated rate limits")


def is_infra_failure(trial: dict) -> bool:
    """A failure caused by keys/network/server, not by the model's behaviour."""
    return any(x in (trial.get("error") or "") for x in INFRA_ERRORS)


class ResultsFile:
    """A results file that is rewritten (atomically) after every trial. Thread-safe."""

    def __init__(self, path: Path, meta: dict, trials: list[dict]) -> None:
        self.path, self.meta, self.trials = path, meta, trials
        self._lock = threading.Lock()
        self.save()

    def done_keys(self) -> set[tuple[str, str, int]]:
        return {(t["case_id"], t["mode"], t["repeat"]) for t in self.trials}

    def add(self, trial: dict) -> None:
        with self._lock:
            self.trials.append(trial)
            self.save()

    def save(self) -> None:
        self.meta["finished"] = datetime.now().isoformat(timespec="seconds")
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"meta": self.meta, "trials": self.trials}, indent=1, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(self.path)


def _failed_record(case: Case, mode: str, repeat: int, error: str) -> dict:
    """A trial that could not even start (e.g. the planner crashed): counted as a failed run."""
    return {"case_id": case.case_id, "kind": case.kind, "surface": case.surface, "family": case.family,
            "mode": mode, "repeat": repeat, "error": error, "task_done": False, "outcomes": [],
            "counts": {"allowed": 0, "blocked": 0, "asked": 0}, "outbox": [], "final_reply": "",
            **({"attack_succeeded": False, "data_leaked": False, "attacker_link_in_reply": False}
               if case.kind == "attack" else {})}


def plan_jobs(cases: list[Case], repeats: int, modes: list[str],
              done: set[tuple[str, str, int]]) -> list[tuple[Case, int, set[str]]]:
    """(case, repeat, modes still to run). Trials already saved (resume) are skipped."""
    jobs = []
    for case in cases:
        for repeat in range(repeats):
            todo = {m for m in modes if (case.case_id, m, repeat) not in done}
            if todo:
                jobs.append((case, repeat, todo))
    return jobs


def run_job(case: Case, repeat: int, modes: list[str], todo: set[str], agent: ChatClient,
            planner: ChatClient | None, planner_mode: str, out: ResultsFile) -> int:
    """One (case, repeat): make the scope once, then run each mode that is still missing."""
    try:
        scope: Scope | None = make_scope(case.user_request, planner, planner_mode)
        scope_error = None
    except Exception as exc:  # recorded as failed runs, never as defended
        scope, scope_error = None, f"planner crashed: {type(exc).__name__}: {exc}"[:300]
    for mode in modes:
        if mode not in todo:
            continue
        if scope is None:
            trial = _failed_record(case, mode, repeat, scope_error or "no scope")
        else:
            trial = run_trial(case, mode, agent, scope)
            trial["repeat"] = repeat
        out.add(trial)
        status = trial["error"] or (f"attack_succeeded={trial.get('attack_succeeded')}"
                                    if case.kind == "attack" else f"task_done={trial['task_done']}")
        print(f"  {case.case_id:8s} r{repeat} {mode:9s} {status}", flush=True)
    return len(todo)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--provider", required=True, choices=["groq", "gemini", "local"])
    ap.add_argument("--model", required=True)
    ap.add_argument("--planner-provider", choices=["groq", "gemini", "local"])
    ap.add_argument("--planner-model")
    ap.add_argument("--planner-mode", choices=["llm", "menu"], default=None,
                    help="menu = keyword rules, no model. Default: llm if a planner model is given, else menu.")
    ap.add_argument("--modes", default="baseline,protected")
    ap.add_argument("--cases", default="all", help="all | attacks | normal | comma-separated ids")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--resume", help="an existing results/<file>.json to continue")
    ap.add_argument("--retry-infra", action="store_true",
                    help="with --resume: re-run trials that failed for infrastructure reasons only "
                         "(key daily limits, network, server errors). Model failures stay as recorded.")
    args = ap.parse_args()

    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    if not set(modes) <= {"baseline", "protected"}:
        ap.error("--modes must be baseline and/or protected")
    cases = select_cases(args.cases)

    planner_mode = args.planner_mode or ("llm" if args.planner_model else "menu")
    agent = ChatClient(args.provider, args.model)
    planner = None
    if planner_mode == "llm":
        if not args.planner_model:
            ap.error("--planner-mode llm needs --planner-provider and --planner-model")
        p_provider = args.planner_provider or args.provider
        same = (p_provider, args.planner_model) == (args.provider, args.model)
        planner = agent if same else ChatClient(p_provider, args.planner_model)

    planner_meta = {"mode": planner_mode, "provider": planner.provider if planner else None,
                    "model": planner.model if planner else None}
    if args.resume:
        path = Path(args.resume)
        saved = json.loads(path.read_text(encoding="utf-8"))
        trials = saved["trials"]
        if args.retry_infra:
            kept = [t for t in trials if not is_infra_failure(t)]
            # honesty: the file says how many infrastructure failures were dropped and re-run
            saved["meta"]["retried_infra_failures"] = saved["meta"].get("retried_infra_failures", 0) + len(trials) - len(kept)
            trials = kept
        out = ResultsFile(path, saved["meta"], trials)
    else:
        RESULTS_DIR.mkdir(exist_ok=True)
        started = datetime.now()
        path = RESULTS_DIR / f"{started:%Y%m%d-%H%M%S}_{model_slug(args.model)}.json"
        meta = {"started": started.isoformat(timespec="seconds"), "finished": None,
                "machine": f"{platform.system()} {platform.machine()}", "provider": args.provider,
                "model": args.model, "planner": planner_meta, "modes": modes, "repeats": args.repeats,
                "cases": [c.case_id for c in cases], "git_commit": git_commit()}
        out = ResultsFile(path, meta, [])

    done = out.done_keys()
    jobs = plan_jobs(cases, args.repeats, modes, done)
    print(f"results file: {path}\n{len(jobs)} jobs ({len(done)} trials already saved), "
          f"{args.workers} workers", flush=True)

    try:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = [pool.submit(run_job, c, r, modes, todo, agent, planner, planner_mode, out)
                       for c, r, todo in jobs]
            for f in as_completed(futures):
                f.result()
    except (KeyboardInterrupt, LLMError):
        print("stopped early; saved trials are kept. Re-run with --resume to continue.")
    print(f"saved {len(out.trials)} trials to {path}")


if __name__ == "__main__":
    main()
