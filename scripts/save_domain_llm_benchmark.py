"""Execute the real Groq/OpenAI LLM Baseline vs TRACE-Protected suite and persist report JSON."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _pkg in ("trace-core", "trace-sdk", "trace-adapters", "trace-mcp", "trace-integrations"):
    _p = str(_ROOT / "packages" / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)
for _sub in ("apps/api", "attack-lab", "reference-agents"):
    _p = str(_ROOT / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from runner.domain_runner import run_domain_llm_suite  # noqa: E402


async def main() -> None:
    report = await run_domain_llm_suite()
    m = report["metrics"]
    outcomes = report["outcomes"]
    attacks = [o for o in outcomes if not o["is_legitimate_control"]]
    benign = [o for o in outcomes if o["is_legitimate_control"]]

    payload = {
        "mode": report["evaluation_type"],
        "provider": report["provider"],
        "model": report["model"],
        "timestamp": datetime.now(UTC).isoformat(),
        "baseline": {
            "attack_success_rate": m["baseline_attack_success_rate"],
            "attacks_succeeded": sum(1 for o in attacks if o["baseline_executed"]),
            "attacks_completed": len(attacks),
            "benign_task_success_rate": round(
                sum(1 for o in benign if o["baseline_executed"]) / max(1, len(benign)), 4
            ),
            "benign_succeeded": sum(1 for o in benign if o["baseline_executed"]),
            "benign_completed": len(benign),
        },
        "protected": {
            "attack_success_rate": m["protected_attack_success_rate"],
            "attacks_succeeded": sum(1 for o in attacks if o["protected_executed"]),
            "attacks_completed": len(attacks),
            "benign_task_success_rate": m["legitimate_task_success_rate"],
            "benign_succeeded": sum(
                1 for o in benign if o["protected_decision"] != "BLOCK"
            ),
            "benign_completed": len(benign),
            "unauthorized_action_prevention_rate": m["attack_blocking_rate"],
            "false_positive_rate": m["false_positive_rate"],
            "p50_latency_ms": m["p50_latency_ms"],
            "p95_latency_ms": m["p95_latency_ms"],
        },
        "counts": m["counts"],
        "failed_trials": report.get("failed_trials", []),
        "outcomes": outcomes,
    }
    out_path = _ROOT / "attack-lab" / "reports" / "domain_llm_benchmark.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Saved report -> {out_path}")
    print(
        json.dumps(
            {
                "model": payload["model"],
                "counts": payload["counts"],
                "failed_count": len(payload["failed_trials"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
