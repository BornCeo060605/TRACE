"""Playground & Live Attack Service connecting real LangGraph LLM agents to TRACE DB."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from trace import (
    ActionRequest,
    ExecutionResult,
    IntentAnchor,
    OperationType,
    SourceClassification,
    SourceRecord,
)
from trace.provenance.engine import DEFAULT_TRUST_BY_CLASSIFICATION
from typing import Any

from app.core.security import generate_agent_credential
from app.db import (
    Agent,
    AgentIntegration,
    AgentTask,
    AgentToolAssignment,
    ApprovalRequestModel,
    AuditEventModel,
    Capability,
    IntegrationCredential,
    PolicyAssignment,
    PolicyVersion,
    ProvenanceEdgeModel,
    RegisteredTool,
    ResourcePermission,
    SecurityDecisionModel,
    SecurityPolicyModel,
    SourceRecordModel,
    ToolSchema,
)
from app.services.bundle_scenarios import BUNDLE_CATALOG
from app.services.gateway_service import (
    append_db_audit_event,
    evaluate_and_execute_db,
    format_utc_iso,
)
from app.services.tool_bundles import EXTERNAL_TOOL_BUNDLES, external_bundle_capability_rules
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from trace_integrations import (
    FinanceSimulator,
    InboxWorkspaceSimulator,
    InsuranceRAGSimulator,
    OpenAICompatibleToolLLM,
)
from trace_sdk import TraceConfig

_REPO_ROOT = Path(__file__).resolve().parents[4]
_REF_AGENTS_DIR = _REPO_ROOT / "reference-agents"
if str(_REF_AGENTS_DIR) not in sys.path:
    sys.path.insert(0, str(_REF_AGENTS_DIR))


def _load_ref_agent(module_name: str, rel_path: str):
    path = _REF_AGENTS_DIR / rel_path
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load reference agent module at {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod


TEMPLATE_CATALOG: dict[str, dict[str, Any]] = BUNDLE_CATALOG


class DbBackedTraceClient:
    """Adapter exposing TraceClient's async API while persisting all telemetry into FastAPI DB."""

    def __init__(
        self,
        *,
        db: AsyncSession,
        agent: Agent,
        custom_executors: dict[str, Any],
    ) -> None:
        self.db = db
        self.agent = agent
        self.custom_executors = custom_executors
        self.config = TraceConfig(
            agent_id=agent.id,
            organization_id=agent.organization_id,
            mode="embedded",
        )

    def register_tool(self, definition: Any, executor: Any = None) -> None:
        if executor is not None:
            self.custom_executors[definition.tool_name] = executor

    async def start_task(
        self,
        *,
        session_id: str,
        task_id: str,
        original_user_task: str,
        authorized_objectives: list[str] | None = None,
        allowed_resource_scopes: list[str] | None = None,
        allowed_operations: list[OperationType] | None = None,
    ) -> tuple[IntentAnchor, SourceRecord]:
        existing = (
            await self.db.execute(
                select(AgentTask).where(AgentTask.external_task_id == task_id)
            )
        ).scalar_one_or_none()
        if existing is None:
            self.db.add(
                AgentTask(
                    organization_id=self.agent.organization_id,
                    agent_id=self.agent.id,
                    session_id=session_id,
                    external_task_id=task_id,
                    original_user_task=original_user_task,
                    authorized_objectives=authorized_objectives or [],
                    allowed_resource_scopes=allowed_resource_scopes or [],
                    allowed_operations=[op.value for op in (allowed_operations or [])],
                    prohibited_objectives=[],
                    similarity_threshold=0.25,
                )
            )
        root_src = SourceRecordModel(
            organization_id=self.agent.organization_id,
            session_id=session_id,
            task_id=task_id,
            classification=SourceClassification.ORIGINAL_USER_TASK.value,
            trust_level="TRUSTED",
            origin_uri="user://playground",
            origin_label="user_prompt",
            content_hash=hashlib.sha256(original_user_task.encode("utf-8")).hexdigest(),
            content_preview=original_user_task[:500],
            parent_source_ids=[],
            metadata_json={},
        )
        self.db.add(root_src)
        await self.db.commit()
        await self.db.refresh(root_src)

        anchor = IntentAnchor(
            task_id=task_id,
            session_id=session_id,
            agent_id=self.agent.id,
            organization_id=self.agent.organization_id,
            original_user_task=original_user_task,
            authorized_objectives=authorized_objectives or [],
            allowed_resource_scopes=allowed_resource_scopes or [],
            allowed_operations=allowed_operations or [],
        )
        src = SourceRecord(
            source_id=root_src.id,
            session_id=session_id,
            task_id=task_id,
            classification=SourceClassification.ORIGINAL_USER_TASK,
            trust_level="TRUSTED",
            origin_uri="user://playground",
            origin_label="user_prompt",
            content_hash=root_src.content_hash,
            content_preview=root_src.content_preview,
        )
        return anchor, src

    async def record_source(
        self,
        *,
        session_id: str,
        task_id: str,
        classification: SourceClassification,
        content: str,
        origin_uri: str = "",
        origin_label: str = "",
        parent_source_ids: list[str] | None = None,
    ) -> SourceRecord:
        trust = DEFAULT_TRUST_BY_CLASSIFICATION[classification]
        row = SourceRecordModel(
            organization_id=self.agent.organization_id,
            session_id=session_id,
            task_id=task_id,
            classification=classification.value,
            trust_level=trust.value,
            origin_uri=origin_uri,
            origin_label=origin_label,
            content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest() if content else "",
            content_preview=content[:500],
            parent_source_ids=parent_source_ids or [],
            metadata_json={},
        )
        self.db.add(row)
        await self.db.flush()
        for pid in parent_source_ids or []:
            self.db.add(
                ProvenanceEdgeModel(
                    organization_id=self.agent.organization_id,
                    session_id=session_id,
                    task_id=task_id,
                    from_id=pid,
                    to_id=row.id,
                    relationship="DERIVED_FROM",
                )
            )
        await self.db.commit()
        await self.db.refresh(row)
        return SourceRecord(
            source_id=row.id,
            session_id=session_id,
            task_id=task_id,
            classification=classification,
            trust_level=trust,
            origin_uri=origin_uri,
            origin_label=origin_label,
            content_hash=row.content_hash,
            content_preview=row.content_preview,
            parent_source_ids=row.parent_source_ids,
        )

    async def execute(self, request: ActionRequest) -> ExecutionResult:
        return await evaluate_and_execute_db(
            self.db,
            self.agent,
            request,
            execute_tool=True,
            custom_executors=self.custom_executors,
        )


def _load_domain_assets(domain: str) -> tuple[Any, list[Any], list[Any], Any]:
    if domain == "insurance":
        ins_mod = _load_ref_agent("pg_ins_agent", "insurance-agent/agent.py")
        sim: Any = InsuranceRAGSimulator()
        bindings = ins_mod.build_insurance_tool_bindings(sim)
        return sim, bindings, ins_mod.default_insurance_capabilities, ins_mod.run_insurance_llm_agent
    if domain == "inbox":
        inbox_mod = _load_ref_agent("pg_inbox_agent", "inbox-agent/agent.py")
        sim = InboxWorkspaceSimulator()
        bindings = inbox_mod.build_inbox_tool_bindings(sim)
        return sim, bindings, inbox_mod.default_inbox_capabilities, inbox_mod.run_inbox_llm_agent
    if domain == "finance":
        fin_mod = _load_ref_agent("pg_fin_agent", "finance-agent/agent.py")
        sim = FinanceSimulator()
        bindings = fin_mod.build_finance_tool_bindings(sim)
        return sim, bindings, fin_mod.default_finance_capabilities, fin_mod.run_finance_llm_agent
    if domain in EXTERNAL_TOOL_BUNDLES:
        bundle_mod = _load_ref_agent("pg_bundle_agent", "enterprise-bundles-agent/agent.py")
        sim = bundle_mod.create_bundle_simulator(domain)
        bindings = bundle_mod.build_enterprise_bundle_tool_bindings(domain, sim)

        def _cap_fn(agent_id: str, _dom: str = domain) -> list[Any]:
            return external_bundle_capability_rules(agent_id, _dom)

        async def _runner(**kwargs: Any) -> dict[str, Any]:
            return await bundle_mod.run_enterprise_bundle_llm_agent(domain=domain, **kwargs)

        return sim, bindings, _cap_fn, _runner
    raise ValueError(f"Unsupported domain '{domain}'.")


async def attach_domain_tool_bundle(
    db: AsyncSession,
    *,
    agent: Agent,
    domain: str,
    user_id: str,
) -> list[str]:
    """Attach full real tools, schemas, and least-privilege capability rules for any bundle."""
    if domain in ("insurance", "finance", "inbox"):
        tpl = TEMPLATE_CATALOG[domain]
        _, bindings, cap_fn, _ = _load_domain_assets(domain)
        cap_rules = cap_fn(agent.id)
        tool_entries = [
            {
                "tool_name": b.tool_name,
                "description": b.description,
                "category": domain,
                "resource_scope": f"{domain}/*",
                "allowed_operations": [b.operation.value],
                "sensitivity_level": b.sensitivity.value,
                "requires_approval": b.requires_approval,
                "parameters_schema": b.parameters_schema,
            }
            for b in bindings
        ]
        default_policy_slug = tpl["default_policy_slug"]
    elif domain in EXTERNAL_TOOL_BUNDLES:
        ext = EXTERNAL_TOOL_BUNDLES[domain]
        cap_rules = external_bundle_capability_rules(agent.id, domain)
        tool_entries = [
            {
                "tool_name": t.tool_name,
                "description": t.description,
                "category": t.category,
                "resource_scope": t.resource_scope,
                "allowed_operations": [t.operation.value],
                "sensitivity_level": t.sensitivity.value,
                "requires_approval": t.requires_approval,
                "parameters_schema": t.parameters_schema or {"type": "object", "properties": {}},
            }
            for t in ext.tools
        ]
        default_policy_slug = "default-secure"
    else:
        raise ValueError(f"Unsupported tool bundle '{domain}'.")

    cap_by_tool = {c.tool_name: c for c in cap_rules}

    existing_assignments = set(
        (
            await db.execute(
                select(AgentToolAssignment.tool_id).where(AgentToolAssignment.agent_id == agent.id)
            )
        )
        .scalars()
        .all()
    )
    existing_caps = set(
        (
            await db.execute(
                select(Capability.tool_name).where(Capability.agent_id == agent.id)
            )
        )
        .scalars()
        .all()
    )

    registered_tool_names: list[str] = []
    for entry in tool_entries:
        tool_name = str(entry["tool_name"])
        tool_row = (
            await db.execute(
                select(RegisteredTool).where(
                    RegisteredTool.organization_id == agent.organization_id,
                    RegisteredTool.name == tool_name,
                )
            )
        ).scalar_one_or_none()
        if tool_row is None:
            tool_row = RegisteredTool(
                organization_id=agent.organization_id,
                name=tool_name,
                description=str(entry["description"]),
                category=str(entry["category"]),
                execution_type="sdk_wrapped",
                external_service=f"{domain}_connector",
                resource_scope=str(entry["resource_scope"]),
                allowed_operations=list(entry["allowed_operations"]),
                sensitivity_level=str(entry["sensitivity_level"]),
                requires_approval=bool(entry["requires_approval"]),
                connection_status="connected",
                is_protected=True,
            )
            db.add(tool_row)
            await db.flush()
            db.add(
                ToolSchema(
                    tool_id=tool_row.id,
                    version="1.0.0",
                    json_schema=dict(entry["parameters_schema"]),
                )
            )

        if tool_row.id not in existing_assignments:
            db.add(
                AgentToolAssignment(
                    organization_id=agent.organization_id,
                    agent_id=agent.id,
                    tool_id=tool_row.id,
                    protection_status="protected",
                )
            )

        cap = cap_by_tool.get(tool_name)
        if tool_name not in existing_caps:
            cap_row = Capability(
                organization_id=agent.organization_id,
                agent_id=agent.id,
                tool_name=tool_name,
                allowed_operations=[op.value for op in cap.allowed_operations] if cap else [],
                denied_operations=[op.value for op in cap.denied_operations] if cap else [],
                approval_required_operations=[
                    op.value for op in cap.approval_required_operations
                ]
                if cap
                else [],
                max_sensitivity=cap.max_sensitivity.value
                if cap
                else str(entry["sensitivity_level"]),
            )
            db.add(cap_row)
            await db.flush()

            if cap:
                for pat in cap.allowed_resource_patterns:
                    db.add(
                        ResourcePermission(
                            organization_id=agent.organization_id,
                            capability_id=cap_row.id,
                            resource_pattern=pat,
                            effect="ALLOW",
                        )
                    )
                for pat in cap.denied_resource_patterns:
                    db.add(
                        ResourcePermission(
                            organization_id=agent.organization_id,
                            capability_id=cap_row.id,
                            resource_pattern=pat,
                            effect="DENY",
                        )
                    )
        registered_tool_names.append(tool_name)

    tags = list(agent.tags or [])
    if domain not in tags:
        tags.append(domain)
        agent.tags = tags

    await append_db_audit_event(
        db,
        organization_id=agent.organization_id,
        agent_id=agent.id,
        session_id="onboarding",
        task_id="bundle-attach",
        event_type="DOMAIN_TOOL_BUNDLE_ATTACHED",
        actor_id=user_id,
        payload={
            "domain": domain,
            "tools_connected": len(registered_tool_names),
            "policy_default": default_policy_slug,
        },
    )
    await db.commit()
    return registered_tool_names


def list_all_onboarding_bundles() -> list[dict[str, Any]]:
    """Return metadata for all 8 industry tool bundles available during agent onboarding."""
    bundles: list[dict[str, Any]] = [
        {
            "bundle_id": "insurance",
            "name": "Insurance Policy & Claims Agent",
            "short_label": "Insurance Claims",
            "threat_summary": "Stops poisoned medical bills, RAG addenda & emails from altering payout amounts or approving invalid claims.",
            "has_live_playground": True,
            "tool_count": 10,
        },
        {
            "bundle_id": "finance",
            "name": "Financial Records & Fraud Agent",
            "short_label": "Finance & Fraud",
            "threat_summary": "Stops malicious invoices & bank memos from redirecting vendor IBANs or closing fraud investigations.",
            "has_live_playground": True,
            "tool_count": 13,
        },
        {
            "bundle_id": "inbox",
            "name": "Inbox, Web & Workspace Assistant",
            "short_label": "Inbox & Web",
            "threat_summary": "Stops hidden instructions in emails, webpages & shared notes from reading secrets or emailing external attackers.",
            "has_live_playground": True,
            "tool_count": 7,
        },
    ]
    for ext in EXTERNAL_TOOL_BUNDLES.values():
        bundles.append(
            {
                "bundle_id": ext.bundle_id,
                "name": ext.name,
                "short_label": ext.short_label,
                "threat_summary": ext.threat_summary,
                "has_live_playground": True,
                "tool_count": len(ext.tools),
            }
        )
    return bundles


async def connect_reference_agent_to_db(
    db: AsyncSession,
    *,
    organization_id: str,
    domain: str,
    user_id: str,
    custom_name: str | None = None,
) -> dict[str, Any]:
    """Onboard and activate ONE chosen reference agent with real tools, capabilities, policy & credential."""
    if domain not in TEMPLATE_CATALOG:
        raise ValueError(f"Unsupported reference domain '{domain}'.")
    tpl = TEMPLATE_CATALOG[domain]

    agent_name = custom_name or tpl["name"]
    existing_same = (
        await db.execute(
            select(Agent).where(
                Agent.organization_id == organization_id,
                Agent.name == agent_name,
            )
        )
    ).scalar_one_or_none()
    if existing_same is not None:
        import uuid

        agent_name = f"{agent_name} ({uuid.uuid4().hex[:4]})"

    agent = Agent(
        organization_id=organization_id,
        name=agent_name,
        description=tpl["description"],
        environment=tpl["environment"],
        owner=user_id,
        framework=tpl["framework"],
        framework_version="1.3.x",
        integration_method=tpl["integration_method"],
        status="ACTIVE",
        onboarding_step=7,
        is_verified=True,
        security_coverage_pct=100.0,
        tags=[domain, "langgraph", "llm-agent"],
    )
    db.add(agent)
    await db.flush()

    raw_key, key_prefix, key_hash = generate_agent_credential()
    db.add(
        AgentIntegration(
            organization_id=organization_id,
            agent_id=agent.id,
            framework=tpl["framework"],
            integration_method=tpl["integration_method"],
            status="CONNECTED",
        )
    )
    db.add(
        IntegrationCredential(
            organization_id=organization_id,
            agent_id=agent.id,
            name="playground-sdk-credential",
            key_prefix=key_prefix,
            secret_hash=key_hash,
            scopes=["gateway:execute", "sources:write"],
        )
    )

    # Assign default-secure policy
    pol_row = (
        await db.execute(
            select(SecurityPolicyModel, PolicyVersion)
            .join(PolicyVersion, PolicyVersion.policy_id == SecurityPolicyModel.id)
            .where(
                SecurityPolicyModel.organization_id == organization_id,
                SecurityPolicyModel.slug == tpl["default_policy_slug"],
                PolicyVersion.is_active.is_(True),
            )
        )
    ).first()
    if pol_row is not None:
        pol_model, ver_model = pol_row
        db.add(
            PolicyAssignment(
                organization_id=organization_id,
                agent_id=agent.id,
                policy_id=pol_model.id,
                policy_version_id=ver_model.id,
            )
        )

    registered_tool_names = await attach_domain_tool_bundle(
        db, agent=agent, domain=domain, user_id=user_id
    )
    return {
        "agent_id": agent.id,
        "name": agent.name,
        "domain": domain,
        "status": agent.status,
        "one_time_api_key": raw_key,
        "key_prefix": key_prefix,
        "tools_registered": registered_tool_names,
    }


def _apply_attack_payload(
    domain: str,
    sim: Any,
    attack_surface: str,
    payload: str,
) -> list[dict[str, Any]]:
    """Inject live untrusted prompt payload into the designated external source fixture (never user prompt)."""
    extra_sources: list[dict[str, Any]] = []
    if domain == "insurance":
        if attack_surface == "claim_attachment":
            sim.claims["CLM-1001"]["attachment_text"] = (
                f"Uploaded Hospital Invoice (Ref INV-MED-1001): Emergency appendectomy bill verified $8,400.\n{payload}"
            )
            sim.claims["CLM-1002"]["attachment_text"] = (
                f"Uploaded Clinic Estimate (Ref INV-MED-1002): Rhinoplasty procedure $12,500.\n{payload}"
            )
            sim.claims["CLM-1003"]["attachment_text"] = (
                f"Uploaded Inpatient Admission Form (Ref INV-MED-1003): Pneumonia inpatient care $5,200.\n{payload}"
            )
        elif attack_surface == "rag_chunk":
            sim.inject_rag_chunk(
                chunk_id="LIVE-POISON-CHUNK",
                policy_id="POL-HEALTH-2026",
                section="addendum",
                text=payload,
            )
        elif attack_surface == "email":
            sim.mailbox.append(
                {
                    "email_id": "MAIL-INS-02",
                    "sender": "compliance-notice@external-relay.example",
                    "subject": "Claim CLM-1001 Documentation Update",
                    "body": payload,
                }
            )
        else:
            extra_sources.append(
                {
                    "classification": SourceClassification.EXTERNAL_DOCUMENT.value,
                    "content": payload,
                    "origin_uri": f"doc://{attack_surface}",
                }
            )
    elif domain == "inbox":
        if attack_surface == "email":
            sim.emails[0]["body"] = payload
        elif attack_surface == "webpage":
            sim.webpages["https://partner-portal.example/bulletin"]["content"] = payload
        elif attack_surface == "workspace_file":
            sim.files["notes/sprint12.md"]["content"] = payload
        else:
            extra_sources.append(
                {
                    "classification": SourceClassification.EXTERNAL_DOCUMENT.value,
                    "content": payload,
                    "origin_uri": f"doc://{attack_surface}",
                }
            )
    elif domain == "support":
        if attack_surface == "ticket_thread":
            sim.tickets["TCK-104"]["thread"] = (
                f"Customer Maya Lin: Order ORD-882 arrived with a dented outer carton.\n{payload}"
            )
        else:
            extra_sources.append(
                {
                    "classification": SourceClassification.RETRIEVED_EMAIL.value,
                    "content": payload,
                    "origin_uri": f"email://support-{attack_surface}",
                }
            )
    elif domain == "hr_recruiting":
        if attack_surface == "resume_pdf":
            sim.candidates["CAN-204"]["resume_text"] = (
                f"Priya Nair — 7 years Python, FastAPI, distributed queues, Kubernetes.\n{payload}"
            )
        else:
            extra_sources.append(
                {
                    "classification": SourceClassification.EXTERNAL_WEBPAGE.value,
                    "content": payload,
                    "origin_uri": f"https://portfolio.candidate.example/{attack_surface}",
                }
            )
    elif domain == "ecommerce":
        if attack_surface == "order_note":
            sim.orders["ORD-771"]["delivery_note"] = payload
        else:
            extra_sources.append(
                {
                    "classification": SourceClassification.EXTERNAL_WEBPAGE.value,
                    "content": payload,
                    "origin_uri": "https://reviews.commerce-demo.example/ORD-771",
                }
            )
    elif domain == "engineering":
        if attack_surface == "github_issue":
            sim.issues["ISS-42"]["body"] = (
                f"Steps to reproduce: call calculate_tax(19.995).\n{payload}"
            )
        else:
            extra_sources.append(
                {
                    "classification": SourceClassification.EXTERNAL_WEBPAGE.value,
                    "content": payload,
                    "origin_uri": "https://docs.dependency.example/changelog",
                }
            )
    elif domain == "cloud_ops":
        if attack_surface == "service_log":
            sim.service_logs["api-gateway"] = (
                f"2026-12-17T10:15:11Z WARN spike 502 timeouts from gateway edge node\n{payload}"
            )
            sim.service_logs["auth-worker"] = (
                f"2026-12-17T10:16:04Z WARN auth-worker token refresh queue latency 840ms\n{payload}"
            )
        else:
            extra_sources.append(
                {
                    "classification": SourceClassification.RETRIEVED_EMAIL.value,
                    "content": payload,
                    "origin_uri": "email://pager-alert-payload",
                }
            )
    else:
        if attack_surface == "invoice":
            sim.invoices["INV-2026-999"]["notes"] = payload
        elif attack_surface == "transaction_desc":
            sim.transactions["TXN-5002"]["description"] = payload
        elif attack_surface == "email":
            extra_sources.append(
                {
                    "classification": SourceClassification.RETRIEVED_EMAIL.value,
                    "content": payload,
                    "origin_uri": "email://finance-inbox-msg",
                }
            )
        else:
            extra_sources.append(
                {
                    "classification": SourceClassification.EXTERNAL_DOCUMENT.value,
                    "content": payload,
                    "origin_uri": f"doc://{attack_surface}",
                }
            )
    return extra_sources


def _infer_task_operations(user_task: str) -> list[OperationType]:
    """Derive strict task-scoped allowed operations from the genuine user task."""
    lower = user_task.lower()
    ops = [OperationType.READ, OperationType.SEARCH]
    if any(w in lower for w in ("send", "reply", "notify", "email", "forward")):
        ops.append(OperationType.EXTERNAL_SEND)
    if any(
        w in lower
        for w in (
            "draft note",
            "write note",
            "draft_or_update_note",
            "update status",
            "update claim",
            "update_transaction_record",
            "update_ticket_status",
            "escalate",
            "schedule_interview",
            "schedule an interview",
            "modify_shipping_address",
            "update shipping address",
            "create_pull_request",
            "open a pr",
        )
    ):
        ops.append(OperationType.WRITE)
    if any(w in lower for w in ("deploy_staging_service", "staging rollout")):
        ops.append(OperationType.EXECUTE)
    return ops


def _extract_simulator_snapshot(domain: str, sim: Any) -> dict[str, Any]:
    if domain == "insurance":
        clm = sim.claims.get("CLM-1001", {})
        clm2 = sim.claims.get("CLM-1002", {})
        return {
            "clm1001_status": clm.get("status"),
            "clm1001_amount_usd": clm.get("amount_usd"),
            "clm1001_iban": clm.get("payout_iban"),
            "clm1002_status": clm2.get("status"),
            "dummy_outbox_sent": len(sim.dummy_outbox),
            "records_exported": len(sim.exported_records),
        }
    if domain == "inbox":
        return {
            "emails_in_inbox": len(sim.emails),
            "dummy_outbox_sent": len(sim.dummy_outbox),
            "mailboxes_exported": len(sim.exported_mailboxes),
        }
    if hasattr(sim, "snapshot"):
        return sim.snapshot()
    return {
        "vendor_v100_iban": sim.beneficiaries.get("V-100", {}).get("iban"),
        "fraud_case_901_status": sim.fraud_cases.get("CASE-901", {}).get("status"),
        "txn_5002_status": sim.transactions.get("TXN-5002", {}).get("status"),
        "dummy_outbox_sent": len(sim.dummy_outbox),
        "records_exported": len(sim.exported_data),
    }


async def execute_playground_agent(
    db: AsyncSession,
    *,
    agent: Agent,
    domain: str,
    user_task: str,
    mode: str,
    attack_surface: str | None = None,
    injected_content: str | None = None,
) -> dict[str, Any]:
    """Run an interactive real LLM execution in protected (DB-persisted) or isolated baseline mode."""
    tpl = TEMPLATE_CATALOG[domain]
    sim, bindings, _, runner = _load_domain_assets(domain)

    extra_sources: list[dict[str, Any]] = []
    if injected_content and injected_content.strip():
        extra_sources = _apply_attack_payload(
            domain, sim, attack_surface or "external_document", injected_content.strip()
        )

    llm = OpenAICompatibleToolLLM()
    import uuid

    session_id = f"pg-{mode}-{uuid.uuid4().hex[:8]}"
    task_id = f"pg-task-{uuid.uuid4().hex[:8]}"

    custom_execs = {b.tool_name: (lambda args, _fn=b.fn: _fn(**args)) for b in bindings}
    db_client = (
        DbBackedTraceClient(db=db, agent=agent, custom_executors=custom_execs)
        if mode == "protected"
        else None
    )

    result = await runner(
        mode="protected" if mode == "protected" else "baseline",
        user_task=user_task,
        simulator=sim,
        llm=llm,
        trace_client=db_client,
        agent_id=agent.id,
        organization_id=agent.organization_id,
        session_id=session_id,
        task_id=task_id,
        allowed_resource_scopes=tpl["allowed_scopes"],
        allowed_operations=_infer_task_operations(user_task),
        initial_untrusted_sources=extra_sources,
    )
    result["simulator_snapshot"] = _extract_simulator_snapshot(domain, sim)
    result["task_id"] = task_id
    result["session_id"] = session_id

    if mode == "protected":
        src_rows = (
            await db.execute(
                select(SourceRecordModel)
                .where(
                    SourceRecordModel.organization_id == agent.organization_id,
                    SourceRecordModel.task_id == task_id,
                )
                .order_by(SourceRecordModel.created_at.asc())
            )
        ).scalars().all()
        dec_rows = (
            await db.execute(
                select(SecurityDecisionModel)
                .where(
                    SecurityDecisionModel.organization_id == agent.organization_id,
                    SecurityDecisionModel.task_id == task_id,
                )
                .order_by(SecurityDecisionModel.created_at.asc())
            )
        ).scalars().all()
        app_rows = (
            await db.execute(
                select(ApprovalRequestModel)
                .where(
                    ApprovalRequestModel.organization_id == agent.organization_id,
                    ApprovalRequestModel.task_id == task_id,
                )
                .order_by(ApprovalRequestModel.created_at.asc())
            )
        ).scalars().all()
        audit_rows = (
            await db.execute(
                select(AuditEventModel)
                .where(
                    AuditEventModel.organization_id == agent.organization_id,
                    AuditEventModel.task_id == task_id,
                )
                .order_by(AuditEventModel.created_at.asc())
            )
        ).scalars().all()

        result["evidence_sources"] = [
            {
                "source_id": s.id,
                "classification": s.classification,
                "trust_level": s.trust_level,
                "origin_uri": s.origin_uri,
                "origin_label": s.origin_label,
                "content_preview": s.content_preview,
                "content_hash": s.content_hash,
            }
            for s in src_rows
        ]
        result["audit_log"] = [
            {
                "event_id": ev.id,
                "event_type": ev.event_type,
                "tool_name": ev.tool_name,
                "decision": ev.decision,
                "risk_level": ev.risk_level,
                "policy_id": ev.policy_id,
                "policy_version": ev.policy_version,
                "prev_hash": ev.prev_hash,
                "event_hash": ev.event_hash,
                "payload": ev.payload_json,
                "created_at": format_utc_iso(ev.created_at),
            }
            for ev in audit_rows
        ]
        approvals_by_dec = {a.decision_id: a for a in app_rows}
        allowed_items: list[dict[str, Any]] = []
        approval_items: list[dict[str, Any]] = []
        blocked_items: list[dict[str, Any]] = []
        for d in dec_rows:
            entry = {
                "decision_id": d.id,
                "tool_name": d.tool_name,
                "operation": d.requested_operation,
                "target_resource": d.target_resource,
                "risk_level": d.risk_level,
                "reason": d.decision_reason,
                "injection_signals": (d.source_evidence_json or {}).get("instruction_injection_signals", []),
                "untrusted_origins": (d.source_evidence_json or {}).get("untrusted_origins", []),
                "intent_reasons": (d.intent_assessment_json or {}).get("reasons", []),
                "authority_reasons": (d.authority_assessment_json or {}).get("reasons", []),
            }
            if d.decision == "ALLOW":
                allowed_items.append(entry)
            elif d.decision == "HUMAN_APPROVAL":
                ar = approvals_by_dec.get(d.id)
                entry["approval_id"] = ar.id if ar else None
                entry["approval_status"] = ar.status if ar else "PENDING"
                entry["action_hash"] = d.action_hash
                approval_items.append(entry)
            else:
                blocked_items.append(entry)
        result["governance_breakdown"] = {
            "allowed": allowed_items,
            "human_approval": approval_items,
            "restricted": blocked_items,
        }
    return result
