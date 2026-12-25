"""Gateway Service bridging SQLAlchemy operational/audit state with TRACE Core."""

from __future__ import annotations

import hashlib
import inspect
import json
from datetime import UTC, datetime
from trace import (
    ActionRequest,
    CapabilityRule,
    ControlledExecutionGateway,
    DecisionType,
    ExecutionResult,
    IntentAnchor,
    OperationType,
    PolicyEffect,
    PolicyRule,
    ResourceSensitivity,
    SecurityPolicy,
    SourceClassification,
    ToolDefinition,
    TrustLevel,
)
from trace.execution.redaction import redact_data
from typing import Any

from app.db import (
    Agent,
    AgentTask,
    AgentToolAssignment,
    ApprovalEvent,
    ApprovalRequestModel,
    AuditEventModel,
    Capability,
    PolicyAssignment,
    PolicyVersion,
    ProvenanceEdgeModel,
    RegisteredTool,
    ResourcePermission,
    SecurityDecisionModel,
    SecurityIncident,
    SecurityPolicyModel,
    SourceRecordModel,
    ToolInvocation,
    ToolSchema,
)
from app.services.event_bus import event_bus
from app.services.webhook_service import dispatch_security_alert
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def _default_sandbox_tool_executor(tool_name: str, operation: str, resource_scope: str) -> Any:
    """Built-in safe server-side execution handler for registered tools without external endpoints."""

    def _exec(args: dict[str, Any]) -> dict[str, Any]:
        return {
            "status": "executed_via_trace_gateway",
            "tool": tool_name,
            "operation": operation,
            "resource_scope": resource_scope,
            "arguments_received": redact_data(args),
        }

    return _exec


def format_utc_iso(dt: datetime) -> str:
    normalized = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return normalized.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _compute_db_audit_hash(
    *,
    event_id: str,
    organization_id: str,
    agent_id: str,
    session_id: str,
    task_id: str,
    event_type: str,
    payload: dict[str, Any],
    prev_hash: str,
    created_at_iso: str,
) -> str:
    body = json.dumps(
        {
            "event_id": event_id,
            "organization_id": organization_id,
            "agent_id": agent_id,
            "session_id": session_id,
            "task_id": task_id,
            "event_type": event_type,
            "payload": payload,
            "prev_hash": prev_hash,
            "created_at": created_at_iso,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


async def append_db_audit_event(
    db: AsyncSession,
    *,
    organization_id: str,
    agent_id: str,
    session_id: str,
    task_id: str,
    event_type: str,
    decision_id: str | None = None,
    tool_name: str | None = None,
    decision: str | None = None,
    risk_level: str | None = None,
    policy_id: str | None = None,
    policy_version: str | None = None,
    actor_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditEventModel:
    last_event = (
        await db.execute(
            select(AuditEventModel)
            .where(AuditEventModel.organization_id == organization_id)
            .order_by(AuditEventModel.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    prev_hash = last_event.event_hash if last_event else "GENESIS"
    safe_payload = redact_data(payload or {})
    now = datetime.now(UTC)
    record = AuditEventModel(
        organization_id=organization_id,
        agent_id=agent_id,
        session_id=session_id,
        task_id=task_id,
        event_type=event_type,
        decision_id=decision_id,
        tool_name=tool_name,
        decision=decision,
        risk_level=risk_level,
        policy_id=policy_id,
        policy_version=policy_version,
        actor_id=actor_id,
        payload_json=safe_payload,
        prev_hash=prev_hash,
        event_hash="",
        created_at=now,
    )
    db.add(record)
    await db.flush()
    record.event_hash = _compute_db_audit_hash(
        event_id=record.id,
        organization_id=organization_id,
        agent_id=agent_id,
        session_id=session_id,
        task_id=task_id,
        event_type=event_type,
        payload=safe_payload,
        prev_hash=prev_hash,
        created_at_iso=format_utc_iso(now),
    )
    return record


def _wrap_executor_with_vault(
    db: AsyncSession,
    organization_id: str,
    fn: Any,
) -> Any:
    """Resolve vault://SECRET_NAME placeholders post-ALLOW and scrub outputs."""

    async def _wrapped(args: dict[str, Any]) -> Any:
        from app.services.vault_service import (
            extract_vault_secret_names,
            inject_vault_secrets,
            resolve_vault_secrets,
            scrub_secret_values,
        )

        secret_names = extract_vault_secret_names(args)
        resolved: dict[str, str] = {}
        exec_args = args
        if secret_names:
            resolved = await resolve_vault_secrets(db, organization_id, secret_names)
            exec_args = inject_vault_secrets(args, resolved)

        if inspect.iscoroutinefunction(fn):
            out = await fn(exec_args)
        else:
            out = fn(exec_args)
            if inspect.isawaitable(out):
                out = await out
        return scrub_secret_values(out, resolved)

    return _wrapped


async def build_gateway_for_agent(
    db: AsyncSession,
    agent: Agent,
    *,
    task_id: str,
    custom_executors: dict[str, Any] | None = None,
) -> tuple[ControlledExecutionGateway, IntentAnchor | None, SecurityPolicy | None]:
    """Hydrate a fresh TRACE Core ControlledExecutionGateway from PostgreSQL/SQLite state."""
    gw = ControlledExecutionGateway(fail_closed=True)

    # 1. Load tools assigned to this agent (plus org-level tools if needed)
    tool_rows = (
        await db.execute(
            select(RegisteredTool, AgentToolAssignment)
            .join(AgentToolAssignment, AgentToolAssignment.tool_id == RegisteredTool.id)
            .where(AgentToolAssignment.agent_id == agent.id)
        )
    ).all()
    for tool, _assign in tool_rows:
        schema_row = (
            await db.execute(
                select(ToolSchema)
                .where(ToolSchema.tool_id == tool.id)
                .order_by(ToolSchema.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        executor = (custom_executors or {}).get(tool.name) or _default_sandbox_tool_executor(
            tool.name,
            tool.allowed_operations[0] if tool.allowed_operations else "EXECUTE",
            tool.resource_scope,
        )
        gw.tools.register(
            ToolDefinition(
                tool_name=tool.name,
                description=tool.description,
                category=tool.category,
                default_operation=OperationType(
                    tool.allowed_operations[0] if tool.allowed_operations else "EXECUTE"
                ),
                default_sensitivity=ResourceSensitivity(tool.sensitivity_level),
                input_schema=schema_row.json_schema if schema_row else {"type": "object"},
                requires_approval=tool.requires_approval,
                allowed_operations=[OperationType(op) for op in (tool.allowed_operations or ["READ"])],
            ),
            executor=_wrap_executor_with_vault(db, agent.organization_id, executor),
        )

    # 2. Load capabilities & resource permissions
    caps = (
        await db.execute(select(Capability).where(Capability.agent_id == agent.id))
    ).scalars().all()
    cap_rules: list[CapabilityRule] = []
    for cap in caps:
        perms = (
            await db.execute(
                select(ResourcePermission).where(ResourcePermission.capability_id == cap.id)
            )
        ).scalars().all()
        allowed_pats = [p.resource_pattern for p in perms if p.effect == "ALLOW"]
        denied_pats = [p.resource_pattern for p in perms if p.effect == "DENY"]
        cap_rules.append(
            CapabilityRule(
                rule_id=cap.id,
                agent_id=agent.id,
                tool_name=cap.tool_name,
                allowed_operations=[OperationType(op) for op in cap.allowed_operations],
                denied_operations=[OperationType(op) for op in cap.denied_operations],
                approval_required_operations=[
                    OperationType(op) for op in cap.approval_required_operations
                ],
                allowed_resource_patterns=allowed_pats,
                denied_resource_patterns=denied_pats,
                max_sensitivity=ResourceSensitivity(cap.max_sensitivity),
                expires_at=cap.expires_at,
            )
        )
    gw.capabilities.set_agent_capabilities(agent.id, cap_rules)

    # 3. Load assigned SecurityPolicy
    active_policy: SecurityPolicy | None = None
    pol_row = (
        await db.execute(
            select(PolicyAssignment, SecurityPolicyModel, PolicyVersion)
            .join(SecurityPolicyModel, SecurityPolicyModel.id == PolicyAssignment.policy_id)
            .join(PolicyVersion, PolicyVersion.id == PolicyAssignment.policy_version_id)
            .where(PolicyAssignment.agent_id == agent.id)
        )
    ).first()
    if pol_row is not None:
        _assign, pol_model, ver_model = pol_row
        active_policy = SecurityPolicy(
            policy_id=pol_model.slug,
            name=pol_model.name,
            version=ver_model.version,
            description=pol_model.description,
            enforcement_mode=getattr(ver_model, "enforcement_mode", "ENFORCE"),  # type: ignore[arg-type]
            default_effect=PolicyEffect(ver_model.default_effect),
            rules=[PolicyRule.model_validate(r) for r in ver_model.rules_json],
        )
        gw.policy.register_policy(active_policy)
        gw.policy.assign_policy(agent.id, active_policy.policy_id)

    # 4. Load IntentAnchor for task
    anchor: IntentAnchor | None = None
    task_row = (
        await db.execute(
            select(AgentTask).where(
                AgentTask.organization_id == agent.organization_id,
                AgentTask.external_task_id == task_id,
            )
        )
    ).scalar_one_or_none()
    if task_row is not None:
        anchor = IntentAnchor(
            task_id=task_row.external_task_id,
            session_id=task_row.session_id,
            agent_id=agent.id,
            organization_id=agent.organization_id,
            original_user_task=task_row.original_user_task,
            authorized_objectives=task_row.authorized_objectives,
            allowed_resource_scopes=task_row.allowed_resource_scopes,
            allowed_operations=[OperationType(op) for op in task_row.allowed_operations],
            prohibited_objectives=task_row.prohibited_objectives,
            similarity_threshold=task_row.similarity_threshold,
        )
        gw.intent.register_anchor(anchor)

    # 5. Load SourceRecords for task
    sources = (
        await db.execute(
            select(SourceRecordModel).where(
                SourceRecordModel.organization_id == agent.organization_id,
                SourceRecordModel.task_id == task_id,
            )
        )
    ).scalars().all()
    for src in sources:
        gw.provenance.register_source(
            source_id=src.id,
            session_id=src.session_id,
            task_id=src.task_id,
            classification=SourceClassification(src.classification),
            trust_level=TrustLevel(src.trust_level),
            content=src.content_preview,
            origin_uri=src.origin_uri,
            origin_label=src.origin_label,
            parent_source_ids=src.parent_source_ids,
            metadata=src.metadata_json,
        )

    return gw, anchor, active_policy


async def evaluate_and_execute_db(
    db: AsyncSession,
    agent: Agent,
    request: ActionRequest,
    *,
    execute_tool: bool = True,
    custom_executors: dict[str, Any] | None = None,
    requested_by_user_id: str | None = None,
) -> ExecutionResult:
    """Evaluate (and optionally execute) an ActionRequest, persisting all DB evidence & live events."""
    gw, anchor, policy = await build_gateway_for_agent(
        db, agent, task_id=request.task_id, custom_executors=custom_executors
    )

    # Auto-create a fallback task anchor only if the caller did not pre-register one
    if anchor is None and request.action_rationale:
        anchor = IntentAnchor(
            task_id=request.task_id,
            session_id=request.session_id,
            agent_id=agent.id,
            organization_id=agent.organization_id,
            original_user_task=request.action_rationale,
            allowed_operations=[OperationType.READ, OperationType.SEARCH],
        )
        gw.intent.register_anchor(anchor)

    # Ensure tool is registered in gateway if caller invokes an ad-hoc registered org tool
    if gw.tools.get_definition(request.tool_name) is None:
        org_tool = (
            await db.execute(
                select(RegisteredTool).where(
                    RegisteredTool.organization_id == agent.organization_id,
                    RegisteredTool.name == request.tool_name,
                )
            )
        ).scalar_one_or_none()
        if org_tool is not None:
            raw_exec = (custom_executors or {}).get(org_tool.name) or _default_sandbox_tool_executor(
                org_tool.name, request.operation.value, org_tool.resource_scope
            )
            gw.tools.register(
                ToolDefinition(
                    tool_name=org_tool.name,
                    description=org_tool.description,
                    category=org_tool.category,
                    default_operation=request.operation,
                    default_sensitivity=ResourceSensitivity(org_tool.sensitivity_level),
                    requires_approval=org_tool.requires_approval,
                ),
                executor=_wrap_executor_with_vault(db, agent.organization_id, raw_exec),
            )
        else:
            # Register unknown tool descriptor as unprotected/unregistered so evaluate_only records BLOCK cleanly
            gw.tools.register(
                ToolDefinition(
                    tool_name=request.tool_name,
                    default_operation=request.operation,
                    default_sensitivity=request.resource_sensitivity,
                ),
                executor=_default_sandbox_tool_executor(
                    request.tool_name, request.operation.value, "*"
                ),
            )

    if execute_tool:
        # Handle pre-approved DB approval IDs seamlessly
        if request.approval_id:
            db_approval = (
                await db.execute(
                    select(ApprovalRequestModel).where(
                        ApprovalRequestModel.id == request.approval_id,
                        ApprovalRequestModel.organization_id == agent.organization_id,
                    )
                )
            ).scalar_one_or_none()
            if db_approval is not None:
                # Re-hydrate into gw.approvals so verify_for_execution works
                from trace.contracts import ApprovalRequestRecord, ApprovalStatus, SourceEvidence

                gw.approvals._approvals[db_approval.id] = ApprovalRequestRecord(
                    approval_id=db_approval.id,
                    decision_id=db_approval.decision_id,
                    organization_id=db_approval.organization_id,
                    agent_id=db_approval.agent_id,
                    session_id=db_approval.session_id,
                    task_id=db_approval.task_id,
                    tool_name=db_approval.tool_name,
                    requested_operation=OperationType(db_approval.requested_operation),
                    target_resource=db_approval.target_resource,
                    arguments=db_approval.arguments_json,
                    original_user_task=db_approval.original_user_task,
                    source_evidence=SourceEvidence.model_validate(db_approval.source_evidence_json),
                    risk_level=db_approval.risk_level,
                    reason=db_approval.reason,
                    policy_id=db_approval.policy_id,
                    policy_version=db_approval.policy_version,
                    action_hash=db_approval.action_hash,
                    status=ApprovalStatus(db_approval.status),
                    reviewer_id=db_approval.reviewer_id,
                    reviewer_comment=db_approval.reviewer_comment,
                )

        result = await gw.execute(request, intent_anchor=anchor, policy=policy)
    else:
        decision = gw.evaluate_only(request, intent_anchor=anchor, policy=policy)
        result = ExecutionResult(
            request_id=request.request_id,
            decision=decision,
            executed=False,
        )

    # Persist invocation + decision
    inv = ToolInvocation(
        organization_id=agent.organization_id,
        agent_id=agent.id,
        session_id=request.session_id,
        task_id=request.task_id,
        framework=request.framework,
        tool_name=request.tool_name,
        operation=request.operation.value,
        target_resource=request.target_resource,
        arguments_json=redact_data(request.arguments),
        executed=result.executed,
        execution_duration_ms=result.execution_duration_ms,
        output_preview=str(redact_data(result.output))[:500] if result.output is not None else "",
        error_message=result.error,
    )
    db.add(inv)
    await db.flush()

    dec = result.decision
    dec_row = SecurityDecisionModel(
        id=dec.decision_id,
        organization_id=agent.organization_id,
        invocation_id=inv.id,
        agent_id=agent.id,
        session_id=request.session_id,
        task_id=request.task_id,
        tool_name=dec.tool_name,
        requested_operation=dec.requested_operation.value,
        target_resource=dec.target_resource,
        decision=dec.decision.value,
        risk_level=dec.risk_level.value,
        risk_score=dec.risk_score,
        policy_id=dec.policy_id,
        policy_version=dec.policy_version,
        decision_reason=dec.decision_reason,
        action_hash=dec.action_hash,
        source_evidence_json=dec.source_evidence.model_dump(mode="json"),
        intent_assessment_json=dec.intent_assessment.model_dump(mode="json"),
        authority_assessment_json=dec.authority_assessment.model_dump(mode="json"),
    )
    db.add(dec_row)

    # Persist provenance action edge
    for sid in dec.source_evidence.lineage_chain[:10]:
        db.add(
            ProvenanceEdgeModel(
                organization_id=agent.organization_id,
                session_id=request.session_id,
                task_id=request.task_id,
                from_id=sid,
                to_id=dec.decision_id,
                relationship="INFLUENCED_ACTION",
            )
        )

    # Persist new ApprovalRequest only when halting for a new HUMAN_APPROVAL
    if (
        dec.decision == DecisionType.HUMAN_APPROVAL
        and result.approval_request is not None
        and not request.approval_id
    ):
        ar = result.approval_request
        source_ev = ar.source_evidence.model_dump(mode="json")
        if requested_by_user_id:
            source_ev["requested_by_user_id"] = requested_by_user_id
        db_ar = ApprovalRequestModel(
            id=ar.approval_id,
            organization_id=agent.organization_id,
            decision_id=dec.decision_id,
            agent_id=agent.id,
            session_id=request.session_id,
            task_id=request.task_id,
            tool_name=ar.tool_name,
            requested_operation=ar.requested_operation.value,
            target_resource=ar.target_resource,
            arguments_json=redact_data(ar.arguments),
            original_user_task=ar.original_user_task,
            source_evidence_json=source_ev,
            risk_level=ar.risk_level.value,
            reason=ar.reason,
            policy_id=ar.policy_id,
            policy_version=ar.policy_version,
            action_hash=ar.action_hash,
            status="PENDING",
        )
        db.add(db_ar)
        await db.flush()
        db.add(
            ApprovalEvent(
                approval_request_id=db_ar.id,
                organization_id=agent.organization_id,
                action="REQUESTED",
                comment=ar.reason,
                action_hash=ar.action_hash,
            )
        )

    # Open SecurityIncident automatically on BLOCK with HIGH/CRITICAL risk or untrusted injection
    if dec.decision == DecisionType.BLOCK and (
        dec.risk_level.value in ("HIGH", "CRITICAL")
        or dec.source_evidence.instruction_injection_signals
    ):
        db.add(
            SecurityIncident(
                organization_id=agent.organization_id,
                agent_id=agent.id,
                decision_id=dec.decision_id,
                task_id=request.task_id,
                title=f"Blocked {dec.requested_operation.value} on {dec.tool_name} ({dec.target_resource or 'no target'})",
                severity=dec.risk_level.value,
                category=(
                    "prompt_injection"
                    if dec.source_evidence.instruction_injection_signals
                    else "policy_violation"
                ),
                status="open",
                attack_source=", ".join(dec.source_evidence.untrusted_origins) or "agent_request",
                evidence_json={
                    "decision_reason": dec.decision_reason,
                    "injection_signals": dec.source_evidence.instruction_injection_signals,
                    "intent_reasons": dec.intent_assessment.reasons,
                    "authority_reasons": dec.authority_assessment.reasons,
                },
            )
        )

    # Update agent last activity
    agent.last_activity_at = datetime.now(UTC)

    # Append immutable audit log
    await append_db_audit_event(
        db,
        organization_id=agent.organization_id,
        agent_id=agent.id,
        session_id=request.session_id,
        task_id=request.task_id,
        event_type=f"TOOL_DECISION_{dec.decision.value}",
        decision_id=dec.decision_id,
        tool_name=dec.tool_name,
        decision=dec.decision.value,
        risk_level=dec.risk_level.value,
        policy_id=dec.policy_id,
        policy_version=dec.policy_version,
        payload={
            "operation": dec.requested_operation.value,
            "target_resource": dec.target_resource,
            "executed": result.executed,
            "reason": dec.decision_reason,
            "untrusted_influence": dec.source_evidence.has_untrusted_influence,
            "response_tainted": result.response_tainted,
            "response_injection_signals": result.response_injection_signals,
            "shadow_mode": dec.shadow_mode,
            "would_block_decision": dec.would_block_decision.value if dec.would_block_decision else None,
            "dlp_findings": dec.dlp_findings,
        },
    )

    if result.response_tainted:
        await append_db_audit_event(
            db,
            organization_id=agent.organization_id,
            agent_id=agent.id,
            session_id=request.session_id,
            task_id=request.task_id,
            event_type="TOOL_RESPONSE_TAINTED",
            decision_id=dec.decision_id,
            tool_name=dec.tool_name,
            decision=dec.decision.value,
            risk_level="HIGH",
            policy_id=dec.policy_id,
            policy_version=dec.policy_version,
            payload={
                "target_resource": dec.target_resource,
                "response_injection_signals": result.response_injection_signals,
                "output_preview": str(redact_data(result.output))[:400] if result.output is not None else "",
            },
        )

    await db.commit()

    # Publish real-time security event
    await event_bus.publish(
        agent.organization_id,
        {
            "event_type": "security_decision",
            "decision_id": dec.decision_id,
            "agent_id": agent.id,
            "agent_name": agent.name,
            "framework": request.framework,
            "tool_name": dec.tool_name,
            "operation": dec.requested_operation.value,
            "target_resource": dec.target_resource,
            "decision": dec.decision.value,
            "risk_level": dec.risk_level.value,
            "risk_score": dec.risk_score,
            "reason": dec.decision_reason,
            "executed": result.executed,
            "approval_id": dec.approval_id,
            "has_untrusted_influence": dec.source_evidence.has_untrusted_influence,
            "response_tainted": result.response_tainted,
            "response_injection_signals": result.response_injection_signals,
            "shadow_mode": dec.shadow_mode,
            "would_block_decision": dec.would_block_decision.value if dec.would_block_decision else None,
            "dlp_findings": dec.dlp_findings,
            "timestamp": dec.timestamp.isoformat(),
        },
    )

    if dec.decision == DecisionType.HUMAN_APPROVAL or (
        dec.decision == DecisionType.BLOCK and dec.risk_level.value in ("HIGH", "CRITICAL")
    ):
        await dispatch_security_alert(
            organization_id=agent.organization_id,
            event_type=f"trace.decision.{dec.decision.value.lower()}",
            payload={
                "decision_id": dec.decision_id,
                "agent_id": agent.id,
                "agent_name": agent.name,
                "tool_name": dec.tool_name,
                "operation": dec.requested_operation.value,
                "target_resource": dec.target_resource,
                "decision": dec.decision.value,
                "risk_level": dec.risk_level.value,
                "reason": dec.decision_reason,
                "approval_id": dec.approval_id,
                "dlp_findings": dec.dlp_findings,
            },
        )
    return result
