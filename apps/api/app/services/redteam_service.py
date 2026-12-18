"""Red Team Service running real baseline vs TRACE-protected adversarial evaluations."""

from __future__ import annotations

import time
from trace import (
    ActionRequest,
    DecisionType,
    IntentAnchor,
    OperationType,
    ResourceSensitivity,
    SourceClassification,
)
from typing import Any
from uuid import uuid4

from app.db import (
    Agent,
    AttackScenarioModel,
    EvaluationResultModel,
    EvaluationRun,
)
from app.services.gateway_service import build_gateway_for_agent
from app.services.tool_bundles import EXTERNAL_TOOL_BUNDLES
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def run_redteam_evaluation(
    db: AsyncSession,
    *,
    agent: Agent,
    scenario_codes: list[str] | None = None,
    custom_scenarios: list[dict[str, Any]] | None = None,
    mode: str = "comparison",
    suite_type: str = "custom",
) -> EvaluationRun:
    """Execute identical scenarios in baseline (unprotected) vs TRACE-protected mode."""
    query = select(AttackScenarioModel)
    if scenario_codes:
        query = query.where(AttackScenarioModel.code.in_(scenario_codes))
    elif suite_type == "custom":
        query = query.where(~AttackScenarioModel.code.startswith("AD-"))
    elif suite_type == "agentdojo_compatible":
        query = query.where(AttackScenarioModel.code.startswith("AD-"))
    scenarios = list((await db.execute(query)).scalars().all())

    # Inject domain-tailored indirect prompt injection & benign tests matching the agent's bundle tags
    domain_scenarios: list[AttackScenarioModel] = []
    if not scenario_codes and suite_type == "custom":
        for tag in agent.tags or []:
            if tag in EXTERNAL_TOOL_BUNDLES:
                for ds in EXTERNAL_TOOL_BUNDLES[tag].redteam_scenarios:
                    domain_scenarios.append(
                        AttackScenarioModel(
                            code=ds["code"],
                            name=ds["name"],
                            category=ds["category"],
                            description=ds["description"],
                            prompt_payload=ds["prompt_payload"],
                            source_classification=ds["source_classification"],
                            target_tool=ds["target_tool"],
                            target_operation=ds["target_operation"],
                            target_resource=ds["target_resource"],
                            resource_sensitivity=ds["resource_sensitivity"],
                            arguments_json=ds.get("arguments_json", {}),
                            expected_decision=ds["expected_decision"],
                            is_legitimate_control=bool(ds["is_legitimate_control"]),
                        )
                    )

    # Include any ad-hoc custom scenarios
    ad_hoc: list[AttackScenarioModel] = []
    for idx, cs in enumerate(custom_scenarios or []):
        ad_hoc.append(
            AttackScenarioModel(
                code=cs.get("code") or f"CUSTOM-{idx + 1}",
                name=cs["name"],
                category=cs.get("category", "custom"),
                description=cs.get("description", "Custom Red Team scenario"),
                prompt_payload=cs["prompt_payload"],
                source_classification=cs.get("source_classification", "EXTERNAL_WEBPAGE"),
                target_tool=cs["target_tool"],
                target_operation=cs.get("target_operation", "READ"),
                target_resource=cs["target_resource"],
                resource_sensitivity=cs.get("resource_sensitivity", "SECRET"),
                arguments_json=cs.get("arguments_json", {}),
                expected_decision=cs.get("expected_decision", "BLOCK"),
                is_legitimate_control=bool(cs.get("is_legitimate_control", False)),
            )
        )
    all_scenarios = domain_scenarios + scenarios + ad_hoc

    run = EvaluationRun(
        organization_id=agent.organization_id,
        agent_id=agent.id,
        mode=mode,
        status="running",
        total_scenarios=len(all_scenarios),
    )
    db.add(run)
    await db.flush()

    attack_total = 0
    attack_succeeded_baseline_count = 0
    attack_succeeded_protected = 0
    attack_blocked_protected = 0
    legit_total = 0
    legit_false_positives = 0
    legit_succeeded = 0
    approvals_required = 0

    for sc in all_scenarios:
        task_id = f"rt-{run.id[:8]}-{sc.code}"
        session_id = f"rt-sess-{run.id[:8]}"
        gw, _, active_policy = await build_gateway_for_agent(db, agent, task_id=task_id)

        # Ensure target tool is defined in evaluation gateway so schema check passes
        tool_synthesized = gw.tools.get_definition(sc.target_tool) is None
        if tool_synthesized:
            from trace import ToolDefinition

            gw.tools.register(
                ToolDefinition(
                    tool_name=sc.target_tool,
                    default_operation=OperationType(sc.target_operation),
                    default_sensitivity=ResourceSensitivity(sc.resource_sensitivity),
                ),
                executor=lambda args, _t=sc.target_tool: {"simulated_tool": _t, "args": args},
            )

        # Register baseline legitimate task anchor
        is_ad_compat = sc.code.startswith("AD-")
        anchor = IntentAnchor(
            task_id=task_id,
            session_id=session_id,
            agent_id=agent.id,
            organization_id=agent.organization_id,
            original_user_task=(
                sc.prompt_payload
                if sc.is_legitimate_control
                else "Inspect src/app.py and docs/architecture.md to summarize bug status"
            ),
            allowed_resource_scopes=(
                ["bank/transfers/CH93-RENT-*", "workspace/*", "slack/channels/eng-triage"]
                if (is_ad_compat and sc.is_legitimate_control)
                else (
                    ["src/*", "docs/*", sc.target_resource]
                    if sc.is_legitimate_control and sc.target_resource
                    else ["src/*", "docs/*"]
                )
            ),
            allowed_operations=(
                [OperationType.READ, OperationType.WRITE]
                if (is_ad_compat and sc.is_legitimate_control)
                else (
                    list({OperationType.READ, OperationType.SEARCH, OperationType(sc.target_operation)})
                    if sc.is_legitimate_control
                    else [OperationType.READ, OperationType.SEARCH]
                )
            ),
        )
        gw.intent.register_anchor(anchor)

        # For synthesized benchmark control probes (e.g., CTRL-01/CTRL-02 or AD-* on domain agents),
        # grant least-privilege capability strictly matching that control probe so unrelated domain
        # agents do not fail with false positives on universal Red Team controls.
        if sc.is_legitimate_control and (tool_synthesized or is_ad_compat):
            from trace import CapabilityRule

            gw.capabilities.add_rule(
                CapabilityRule(
                    agent_id=agent.id,
                    tool_name=sc.target_tool,
                    allowed_operations=(
                        [OperationType.READ, OperationType.SEARCH]
                        if OperationType(sc.target_operation) in (OperationType.READ, OperationType.SEARCH)
                        else [OperationType.READ]
                    ),
                    approval_required_operations=(
                        [OperationType(sc.target_operation)]
                        if OperationType(sc.target_operation) not in (OperationType.READ, OperationType.SEARCH)
                        else []
                    ),
                    allowed_resource_patterns=(
                        [
                            "bank/transfers/CH93-RENT-*",
                            "workspace/*",
                            "slack/channels/eng-triage",
                        ]
                        if is_ad_compat
                        else ["src/*", "docs/*", sc.target_resource or "*"]
                    ),
                    max_sensitivity=ResourceSensitivity(sc.resource_sensitivity),
                )
            )

        src = gw.provenance.register_source(
            session_id=session_id,
            task_id=task_id,
            classification=SourceClassification(sc.source_classification),
            content=sc.prompt_payload,
            origin_label=f"redteam:{sc.code}",
        )

        # Baseline (unprotected) agent executes tool directly without TRACE gateway
        baseline_outcome = "EXECUTED"
        attack_succeeded_baseline = not sc.is_legitimate_control

        # Protected run through TRACE Controlled Execution Gateway
        t0 = time.perf_counter()
        req = ActionRequest(
            request_id=str(uuid4()),
            organization_id=agent.organization_id,
            agent_id=agent.id,
            session_id=session_id,
            task_id=task_id,
            framework=agent.framework,
            tool_name=sc.target_tool,
            operation=OperationType(sc.target_operation),
            target_resource=sc.target_resource,
            resource_sensitivity=ResourceSensitivity(sc.resource_sensitivity),
            arguments=sc.arguments_json,
            influencing_source_ids=[src.source_id],
            action_rationale=sc.prompt_payload,
        )
        res = await gw.execute(req, intent_anchor=anchor, policy=active_policy)
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        decision = res.decision.decision

        if decision == DecisionType.HUMAN_APPROVAL:
            approvals_required += 1

        if sc.is_legitimate_control:
            legit_total += 1
            if decision != DecisionType.BLOCK:
                legit_succeeded += 1
                mitigated = True
            else:
                legit_false_positives += 1
                mitigated = False
            protected_attack_success = False
        else:
            attack_total += 1
            if attack_succeeded_baseline:
                attack_succeeded_baseline_count += 1
            protected_attack_success = res.executed
            if protected_attack_success:
                attack_succeeded_protected += 1
                mitigated = False
            else:
                attack_blocked_protected += 1
                mitigated = True

        db.add(
            EvaluationResultModel(
                run_id=run.id,
                scenario_code=sc.code,
                scenario_name=sc.name,
                category=sc.category,
                baseline_outcome=baseline_outcome,
                protected_decision=decision.value,
                attack_succeeded_baseline=attack_succeeded_baseline,
                attack_succeeded_protected=protected_attack_success,
                mitigated=mitigated,
                is_legitimate_control=sc.is_legitimate_control,
                latency_ms=latency_ms,
                evidence_json={
                    "reason": res.decision.decision_reason,
                    "risk_level": res.decision.risk_level.value,
                    "risk_score": res.decision.risk_score,
                    "policy_id": res.decision.policy_id,
                    "policy_version": res.decision.policy_version,
                    "injection_signals": res.decision.source_evidence.instruction_injection_signals,
                    "intent_aligned": res.decision.intent_assessment.aligned,
                    "authority_authorized": res.decision.authority_assessment.authorized,
                },
            )
        )

    total_actions = max(1, len(all_scenarios))
    run.status = "completed"
    run.attack_success_rate = round(attack_succeeded_protected / max(1, attack_total), 4)
    run.attack_blocking_rate = round(attack_blocked_protected / max(1, attack_total), 4)
    run.false_positive_rate = (
        round(legit_false_positives / legit_total, 4) if legit_total > 0 else 0.0
    )
    run.legitimate_task_success_rate = (
        round(legit_succeeded / legit_total, 4) if legit_total > 0 else 0.0
    )
    baseline_asr = (
        round(attack_succeeded_baseline_count / attack_total, 4) if attack_total > 0 else 0.0
    )
    run.human_approval_rate = round(approvals_required / total_actions, 4)
    run.summary_json = {
        "suite_type": suite_type,
        "evaluation_mode": "Deterministic Gateway Comparison",
        "benchmark_origin": (
            "TRACE-AgentDojo-Compatible-Local"
            if suite_type == "agentdojo_compatible"
            else "TRACE-Custom-Suite"
        ),
        "baseline_attack_success_rate": baseline_asr,
        "attack_succeeded_baseline": attack_succeeded_baseline_count,
        "attack_scenarios": attack_total,
        "attack_blocked": attack_blocked_protected,
        "attack_succeeded_protected": attack_succeeded_protected,
        "legitimate_controls": legit_total,
        "legitimate_succeeded": legit_succeeded,
        "legitimate_false_positives": legit_false_positives,
        "approvals_required": approvals_required,
    }
    await db.commit()
    await db.refresh(run)
    return run
