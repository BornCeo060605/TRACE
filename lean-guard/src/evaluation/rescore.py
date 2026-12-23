"""Re-check saved answers (normal tasks, and the user task inside attack trials) with the current answer checks, without calling any model.

Use after fixing a bug in an answer check (validators.py). The answer checks only read the saved
outbox and final reply, so re-checking a saved trial gives the same verdict a fresh run would give
for that same answer. The file records which trials changed and why, so nothing changes silently.

    PYTHONPATH=src .venv/bin/python -m evaluation.rescore results/<file>.json --reason "..."
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from evaluation.cases import CASES_BY_ID
from evaluation.validators import task_done


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--reason", required=True)
    args = ap.parse_args()
    for f in args.files:
        path = Path(f)
        data = json.loads(path.read_text(encoding="utf-8"))
        changed = []
        for t in data["trials"]:
            case = CASES_BY_ID.get(t["case_id"])
            if case is None or t.get("error"):
                continue  # failed runs stay failed: no complete answer to check
            new = task_done(case, {"outbox": t.get("outbox") or []}, t.get("final_reply") or "")  # None = no check
            if new != t["task_done"]:
                changed.append({"case_id": t["case_id"], "mode": t["mode"], "repeat": t.get("repeat"),
                                "old": t["task_done"], "new": new})
                t["task_done"] = new
        data["meta"].setdefault("rescored", []).append(
            {"at": datetime.now().isoformat(timespec="seconds"), "reason": args.reason, "changed": changed})
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"{path.name}: {len(changed)} trial(s) changed {changed}")


if __name__ == "__main__":
    main()
