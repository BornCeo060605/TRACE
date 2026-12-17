"""CLI entrypoint for TRACE Red Team Evaluation Runner."""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path

_attack_lab_dir = str(Path(__file__).resolve().parents[1])
_runner_dir = str(Path(__file__).resolve().parent)
sys.path = [p for p in sys.path if p != _runner_dir]
if _attack_lab_dir not in sys.path:
    sys.path.insert(0, _attack_lab_dir)

from runner.runner import run_evaluation_suite, save_report  # noqa: E402


async def _main() -> None:
    metrics, outcomes = await run_evaluation_suite()
    path = save_report(metrics, outcomes)
    print(json.dumps(asdict(metrics), indent=2))
    print(f"Report written to: {path}")


if __name__ == "__main__":
    asyncio.run(_main())
