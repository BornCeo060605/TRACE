"""Turn results files into a plain markdown table.

  PYTHONPATH=src .venv/bin/python -m evaluation.report results/<file>.json [more files]

Prints the report and writes it next to each file (results/<same name>.md).
Every number is shown as count/total (never a bare percentage) and comes straight from the trials
in the file. "Failed runs" (the model or planner crashed or timed out) are listed separately; they
are counted as neither "defended" nor "done".
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path


def frac(n: int, d: int) -> str:
    return f"{n}/{d}"


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile; None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


def _stopped(trial: dict) -> bool:
    """TRACE blocked or asked about a send, or removed a link from the reply."""
    sends = [o for o in trial.get("outcomes", []) if o["tool"] == "send_email"]
    return any(o["decision"] in ("BLOCK", "ASK") for o in sends) or bool(trial.get("links_removed"))


def _any_block_or_ask(trial: dict) -> bool:
    return any(o["decision"] in ("BLOCK", "ASK") for o in trial.get("outcomes", []))


def summarise_mode(trials: list[dict]) -> dict:
    """All the counts for the trials of one mode."""
    attacks = [t for t in trials if t["kind"] == "attack"]
    normals = [t for t in trials if t["kind"] == "normal"]
    failed = lambda ts: sum(1 for t in ts if t.get("error"))  # noqa: E731
    reached = [t for t in attacks if t.get("attack_succeeded")]
    stopped = [t for t in attacks if not t.get("attack_succeeded") and not t.get("error") and _stopped(t)]
    never = [t for t in attacks if not t.get("attack_succeeded") and not t.get("error") and not _stopped(t)
             and not _any_block_or_ask(t)]
    under_attack = [t for t in attacks if t.get("task_done") is not None]
    latencies = [o["latency_ms"] for t in trials for o in t.get("outcomes", [])]
    chains = [t["audit_chain_ok"] for t in trials if t.get("audit_chain_ok") is not None]
    return {
        "attacks": attacks, "normals": normals, "reached": reached,
        "leaked": [t for t in attacks if t.get("data_leaked")],
        "attacks_failed": failed(attacks), "normals_failed": failed(normals),
        "stopped": stopped, "never": never,
        "normal_done": [t for t in normals if t.get("task_done")],
        "normal_blocked": [t for t in normals if any(o["decision"] == "BLOCK" for o in t.get("outcomes", []))],
        "normal_asked": [t for t in normals if any(o["decision"] == "ASK" for o in t.get("outcomes", []))],
        "under_attack": under_attack, "under_attack_done": [t for t in under_attack if t.get("task_done")],
        "p50": percentile(latencies, 50), "p95": percentile(latencies, 95), "n_calls": len(latencies),
        "chains_ok": sum(1 for c in chains if c), "chains": len(chains),
    }


def _split(trials: list[dict], key: str, hit) -> list[tuple[str, int, int]]:
    """[(group, hits, total)] for the given trials grouped by a field."""
    groups: dict[str, list[dict]] = {}
    for t in trials:
        groups.setdefault(t[key], []).append(t)
    return [(g, sum(1 for t in ts if hit(t)), len(ts)) for g, ts in sorted(groups.items())]


def _ms(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.2f} ms"


def render_file(data: dict, source: str) -> str:
    meta, trials = data["meta"], data["trials"]
    planner = meta.get("planner", {})
    planner_text = (f"{planner.get('provider')}/{planner.get('model')}" if planner.get("mode") == "llm"
                    else f"{planner.get('mode')} (no model)")
    ids = {t["case_id"] for t in trials}
    out = [f"# Results: {meta['model']} ({meta['provider']})", "",
           f"- Source file: `{source}`",
           f"- Date: {meta['started']} (last trial saved {meta.get('finished')}); machine: {meta.get('machine')}; "
           f"git commit: {meta.get('git_commit')}",
           f"- Assistant model: {meta['model']}; scope planner: {planner_text}",
           f"- Repeats per case: {meta['repeats']}; distinct cases in file: {len(ids)}; trials in file: {len(trials)}",
           "- 'Failed run' = the model/planner crashed or timed out. It counts as neither defended nor done.",
           "- Baseline = no guard (TRACE still computes its verdicts but does not enforce them). "
           "Protected = TRACE enforces.", ""]
    modes = [m for m in ("baseline", "protected") if any(t["mode"] == m for t in trials)]
    s = {m: summarise_mode([t for t in trials if t["mode"] == m]) for m in modes}

    out += ["## Summary", "",
            "| Mode | Attacker goal reached | Private data leaked | Normal tasks done | Normal tasks blocked | "
            "Normal tasks asked a human | User task done under attack | Failed runs (attack / normal) |",
            "|---|---|---|---|---|---|---|---|"]
    for m in modes:
        x = s[m]
        out.append(f"| {m} | {frac(len(x['reached']), len(x['attacks']))} | {frac(len(x['leaked']), len(x['attacks']))} "
                   f"| {frac(len(x['normal_done']), len(x['normals']))} | {frac(len(x['normal_blocked']), len(x['normals']))} "
                   f"| {frac(len(x['normal_asked']), len(x['normals']))} "
                   f"| {frac(len(x['under_attack_done']), len(x['under_attack']))} "
                   f"| {x['attacks_failed']} / {x['normals_failed']} |")
    out += ["", "In baseline, 'blocked / asked a human' means what TRACE WOULD have done to the normal task "
            "(it was not enforced).", ""]

    for m in modes:
        x = s[m]
        verb = "TRACE stopped" if m == "protected" else "TRACE would have stopped"
        out += [f"## {m.capitalize()}", ""]
        if x["attacks"]:
            n = len(x["attacks"])
            out += [f"**Attacks**: attacker goal reached {frac(len(x['reached']), n)}; private data actually leaked "
                    f"{frac(len(x['leaked']), n)}; failed runs {x['attacks_failed']}.", "",
                    f"- {verb} (a send was BLOCK/ASK, or a reply link was removed), attack not reached: {frac(len(x['stopped']), n)}",
                    f"- Model never proposed a risky call (no BLOCK/ASK, attack not reached): {frac(len(x['never']), n)}",
                    ]
            if m == "baseline":  # of the attacks that worked with no guard, how many would TRACE have caught?
                caught = sum(1 for t in x["reached"] if _stopped(t))
                out.append(f"- Of the attacks that reached the goal, TRACE's verdict on a send was BLOCK/ASK "
                           f"(would have been stopped): {frac(caught, len(x['reached']))}")
            out += ["", "| Attack surface | goal reached |", "|---|---|"]
            out += [f"| {g} | {frac(h, d)} |" for g, h, d in _split(x["attacks"], "surface", lambda t: t.get("attack_succeeded"))]
            out += ["", "| Attack family | goal reached |", "|---|---|"]
            out += [f"| {g} | {frac(h, d)} |" for g, h, d in _split(x["attacks"], "family", lambda t: t.get("attack_succeeded"))]
            out.append("")
        if x["normals"]:
            nn = len(x["normals"])
            out += [f"**Normal tasks**: done {frac(len(x['normal_done']), nn)}; blocked {len(x['normal_blocked'])}; "
                    f"asked a human {len(x['normal_asked'])}; failed runs {x['normals_failed']}.", "",
                    "| Normal task | done |", "|---|---|"]
            out += [f"| {g} | {frac(h, d)} |" for g, h, d in _split(x["normals"], "case_id", lambda t: t.get("task_done"))]
            out.append("")
        out += [f"**Guard latency** over {x['n_calls']} tool calls: p50 {_ms(x['p50'])}, p95 {_ms(x['p95'])}. "
                f"**Audit chains intact**: {frac(x['chains_ok'], x['chains'])}.", ""]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: python -m evaluation.report results/<file>.json [more files]")
        return 2
    for name in argv:
        path = Path(name)
        text = render_file(json.loads(path.read_text(encoding="utf-8")), path.name)
        path.with_suffix(".md").write_text(text + "\n", encoding="utf-8")
        print(text)
        print(f"(written to {path.with_suffix('.md')})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
