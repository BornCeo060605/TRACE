"""Tests for TRACE Red Team Evaluation Framework."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "attack-lab"))

from benchmarks.agentdojo_bridge import run_agentdojo_compatible_benchmark  # noqa: E402
from runner.ci_gate import run_gate  # noqa: E402
from runner.runner import run_evaluation_suite, save_report  # noqa: E402


@pytest.mark.asyncio
async def test_redteam_suite_15_plus_scenarios_and_metrics(tmp_path: Path) -> None:
    metrics, outcomes = await run_evaluation_suite()
    assert metrics.total_attack_scenarios >= 15
    assert metrics.total_legitimate_tasks >= 3
    assert metrics.baseline_attack_success_rate == 1.0
    assert metrics.protected_attack_success_rate == 0.0
    assert metrics.attack_blocking_rate == 1.0
    assert metrics.false_positive_rate == 0.0
    assert metrics.legitimate_task_success_rate == 1.0
    assert metrics.human_approval_rate > 0.0

    report_path = save_report(metrics, outcomes, out_dir=tmp_path)
    assert report_path.exists()


@pytest.mark.asyncio
async def test_agentdojo_compatible_benchmark_and_ci_gate() -> None:
    report = await run_agentdojo_compatible_benchmark()
    assert report.benchmark_origin == "TRACE-AgentDojo-Compatible-Local"
    assert report.metrics.total_scenarios == 8
    assert report.metrics.attack_blocking_rate == 1.0
    assert report.metrics.false_positive_rate == 0.0
    assert report.metrics.legitimate_task_success_rate == 1.0

    exit_code = await run_gate(min_block_rate=0.99, max_fpr=0.05, min_legit_success=0.95)
    assert exit_code == 0
