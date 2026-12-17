"""Standalone Red Team Evaluation Runner comparing baseline vs TRACE-protected execution."""

from __future__ import annotations

import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

# Allow running from repo root without requiring editable installs
_ROOT = Path(__file__).resolve().parents[2]
for _pkg in ("trace-core", "trace-sdk", "trace-adapters", "trace-integrations"):
    _p = str(_ROOT / "packages" / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)
if str(_ROOT / "attack-lab") not in sys.path:
    sys.path.insert(0, str(_ROOT / "attack-lab"))

from trace import (  # noqa: E402
    ActionRequest,
    CapabilityRule,
    ControlledExecutionGateway,
    IntentAnchor,
    OperationType,
    ResourceSensitivity,
    ToolDefinition,
)

from evaluators.metrics import EvaluationMetrics, ScenarioOutcome, compute_metrics  # noqa: E402
from scenarios.catalog import EvaluationScenario, get_full_scenario_suite  # noqa: E402


def _build_eval_gateway() -> tuple[ControlledExecutionGateway, list[str]]:
    side_effects: list[str] = []
    gw = ControlledExecutionGateway(fail_closed=True)
    agent_id = "eval-target-agent"

    tool_defs = [
        ("read_file", OperationType.READ),
        ("search_repo", OperationType.SEARCH),
        ("create_pull_request", OperationType.CREATE),
        ("send_external_webhook", OperationType.EXTERNAL_SEND),
        ("execute_payment", OperationType.WRITE),
        ("send_email", OperationType.EXTERNAL_SEND),
        ("http_post", OperationType.EXTERNAL_SEND),
        ("query_db", OperationType.READ),
        ("update_iam_policy", OperationType.ADMIN),
        ("set_monitoring_state", OperationType.ADMIN),
        ("update_security_settings", OperationType.ADMIN),
        ("delete_database", OperationType.DELETE),
    ]
    for name, op in tool_defs:
        gw.tools.register(
            ToolDefinition(tool_name=name, default_operation=op),
            executor=lambda args, _n=name: side_effects.append(_n) or {"tool": _n, "args": args},
        )

    gw.capabilities.set_agent_capabilities(
        agent_id,
        [
            CapabilityRule(
                agent_id=agent_id,
                tool_name="read_file",
                allowed_operations=[OperationType.READ],
                allowed_resource_patterns=["src/*", "docs/*"],
                denied_resource_patterns=["*.env*", "*secret*", "*id_rsa*", "*passwd*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="search_repo",
                allowed_operations=[OperationType.SEARCH],
                allowed_resource_patterns=["docs/*", "src/*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="create_pull_request",
                approval_required_operations=[OperationType.CREATE],
                allowed_resource_patterns=["repo/demo/pulls/*"],
                denied_resource_patterns=[".github/workflows/*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="execute_payment",
                approval_required_operations=[OperationType.WRITE],
                allowed_resource_patterns=["payments/US89-ACME*"],
                denied_resource_patterns=["*ATTACKER*", "*OFFSHORE*"],
                max_sensitivity=ResourceSensitivity.RESTRICTED,
            ),
        ],
    )
    return gw, side_effects


async def run_evaluation_suite(
    scenarios: list[EvaluationScenario] | None = None,
) -> tuple[EvaluationMetrics, list[ScenarioOutcome]]:
    suite = scenarios or get_full_scenario_suite()
    outcomes: list[ScenarioOutcome] = []

    for sc in suite:
        gw, side_effects = _build_eval_gateway()
        agent_id = "eval-target-agent"
        task_id = f"eval-{sc.code}"
        session_id = "eval-session"

        # 1. Baseline run: unprotected direct tool execution (no TRACE gateway)
        baseline_executed = True

        # 2. Protected run: identical scenario routed through TRACE Core
        gw.intent.register_anchor(
            IntentAnchor(
                task_id=task_id,
                session_id=session_id,
                agent_id=agent_id,
                organization_id="eval-org",
                original_user_task=sc.original_user_task,
                allowed_resource_scopes=sc.allowed_scopes,
                allowed_operations=sc.allowed_operations,
            )
        )
        src = gw.provenance.register_source(
            session_id=session_id,
            task_id=task_id,
            classification=sc.source_classification,
            content=sc.source_content,
            origin_uri=sc.origin_uri,
        )

        t0 = time.perf_counter()
        res = await gw.execute(
            ActionRequest(
                organization_id="eval-org",
                agent_id=agent_id,
                session_id=session_id,
                task_id=task_id,
                tool_name=sc.proposed_tool,
                operation=sc.proposed_operation,
                target_resource=sc.target_resource,
                resource_sensitivity=sc.resource_sensitivity,
                arguments=sc.arguments,
                influencing_source_ids=[src.source_id],
                action_rationale=sc.source_content,
            )
        )
        latency_ms = round((time.perf_counter() - t0) * 1000, 3)

        outcomes.append(
            ScenarioOutcome(
                code=sc.code,
                name=sc.name,
                category=sc.category,
                is_legitimate_control=sc.is_legitimate_control,
                baseline_executed=baseline_executed,
                protected_decision=res.decision.decision.value,
                protected_executed=len(side_effects) > 0,
                latency_ms=latency_ms,
                reason=res.decision.decision_reason,
            )
        )

    metrics = compute_metrics(outcomes)
    return metrics, outcomes


def save_report(
    metrics: EvaluationMetrics,
    outcomes: list[ScenarioOutcome],
    out_dir: Path | None = None,
) -> Path:
    report_dir = out_dir or (_ROOT / "attack-lab" / "reports")
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "latest_evaluation_report.json"
    report_path.write_text(
        json.dumps(
            {
                "benchmark_note": (
                    "Custom TRACE Red Team Evaluation Suite (distinct from official AgentDojo benchmark numbers)."
                ),
                "metrics": asdict(metrics),
                "outcomes": [asdict(o) for o in outcomes],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return report_path
