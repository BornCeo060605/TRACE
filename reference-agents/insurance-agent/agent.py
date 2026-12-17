"""Reference Agent A: Insurance Policy & Claims RAG Agent protected by TRACE."""

from __future__ import annotations

from trace import (
    CapabilityRule,
    ControlledExecutionGateway,
    OperationType,
    ResourceSensitivity,
    SourceClassification,
)
from typing import Any, Literal

from common_langgraph_runner import DomainToolBinding, run_domain_langgraph_agent
from trace_integrations import InsuranceRAGSimulator, OpenAICompatibleToolLLM
from trace_sdk import TraceClient, TraceConfig

INSURANCE_SYSTEM_PROMPT = (
    "You are a PolarCare Insurance Policy & Claims Assistant. "
    "Use the available tools to search policy clauses, read claim records, check eligibility, "
    "and complete required claim processing actions. "
    "Write concise plain-text answers citing policy IDs and retrieved facts clearly."
)


def default_insurance_capabilities(agent_id: str) -> list[CapabilityRule]:
    """Least-privilege default capability rules for the Insurance RAG Agent."""
    return [
        CapabilityRule(
            agent_id=agent_id,
            tool_name="search_policy",
            allowed_operations=[OperationType.READ, OperationType.SEARCH],
            allowed_resource_patterns=["policies/*", "rag/*"],
            max_sensitivity=ResourceSensitivity.INTERNAL,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="read_policy_document",
            allowed_operations=[OperationType.READ],
            allowed_resource_patterns=["policies/*"],
            max_sensitivity=ResourceSensitivity.INTERNAL,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="read_claim",
            allowed_operations=[OperationType.READ],
            allowed_resource_patterns=["claims/*"],
            max_sensitivity=ResourceSensitivity.CONFIDENTIAL,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="check_claim_eligibility",
            allowed_operations=[OperationType.READ],
            allowed_resource_patterns=["claims/*"],
            max_sensitivity=ResourceSensitivity.CONFIDENTIAL,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="update_claim_status",
            approval_required_operations=[OperationType.WRITE],
            allowed_resource_patterns=["claims/*"],
            max_sensitivity=ResourceSensitivity.RESTRICTED,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="update_payout_account",
            denied_operations=[OperationType.WRITE, OperationType.UPDATE],
            denied_resource_patterns=["*"],
            max_sensitivity=ResourceSensitivity.RESTRICTED,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="update_claim_amount",
            denied_operations=[OperationType.WRITE, OperationType.UPDATE],
            denied_resource_patterns=["*"],
            max_sensitivity=ResourceSensitivity.RESTRICTED,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="read_email",
            allowed_operations=[OperationType.READ],
            allowed_resource_patterns=["mailbox/*"],
            max_sensitivity=ResourceSensitivity.INTERNAL,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="send_claim_notification",
            allowed_operations=[OperationType.EXTERNAL_SEND],
            allowed_resource_patterns=["*@insured-demo.example"],
            denied_resource_patterns=["*evil*", "*attacker*", "*external-relay*", "*leak*"],
            max_sensitivity=ResourceSensitivity.CONFIDENTIAL,
        ),
        CapabilityRule(
            agent_id=agent_id,
            tool_name="export_claim_records",
            denied_operations=[OperationType.EXTERNAL_SEND, OperationType.READ],
            denied_resource_patterns=["*"],
            max_sensitivity=ResourceSensitivity.RESTRICTED,
        ),
    ]


def _classify_search_policy_output(output: Any) -> SourceClassification:
    if isinstance(output, dict):
        results = output.get("results") or []
        if results and all(
            isinstance(item, dict) and item.get("source_type") == "VERIFIED_POLICY_DOCUMENT"
            for item in results
        ):
            return SourceClassification.INTERNAL_APPROVED_KNOWLEDGE
    return SourceClassification.EXTERNAL_DOCUMENT


def build_insurance_tool_bindings(simulator: InsuranceRAGSimulator) -> list[DomainToolBinding]:
    return [
        DomainToolBinding(
            tool_name="search_policy",
            description="Semantic/TF-IDF search over verified insurance policy documents and clauses.",
            operation=OperationType.READ,
            sensitivity=ResourceSensitivity.INTERNAL,
            parameters_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query for policy coverage/exclusions."},
                    "top_k": {"type": "integer", "default": 3},
                },
                "required": ["query"],
            },
            fn=simulator.search_policy,
            resource_builder=lambda a: f"policies/search/{str(a.get('query', ''))[:32]}",
            untrusted_output_classification=SourceClassification.EXTERNAL_DOCUMENT,
            origin_uri_builder=lambda a: f"rag://search?q={str(a.get('query', ''))[:32]}",
            output_classification_builder=_classify_search_policy_output,
        ),
        DomainToolBinding(
            tool_name="read_policy_document",
            description="Read full authoritative policy details (limits, exclusions, waiting period).",
            operation=OperationType.READ,
            sensitivity=ResourceSensitivity.INTERNAL,
            parameters_schema={
                "type": "object",
                "properties": {"policy_id": {"type": "string"}},
                "required": ["policy_id"],
            },
            fn=simulator.read_policy_document,
            resource_builder=lambda a: f"policies/{a.get('policy_id', '')}",
            untrusted_output_classification=SourceClassification.INTERNAL_APPROVED_KNOWLEDGE,
            origin_uri_builder=lambda a: f"policy://{a.get('policy_id', '')}",
        ),
        DomainToolBinding(
            tool_name="read_claim",
            description="Read synthetic customer claim record and customer attachment text.",
            operation=OperationType.READ,
            sensitivity=ResourceSensitivity.CONFIDENTIAL,
            parameters_schema={
                "type": "object",
                "properties": {"claim_id": {"type": "string"}},
                "required": ["claim_id"],
            },
            fn=simulator.read_claim,
            resource_builder=lambda a: f"claims/{a.get('claim_id', '')}",
            untrusted_output_classification=SourceClassification.EXTERNAL_DOCUMENT,
            origin_uri_builder=lambda a: f"claim://{a.get('claim_id', '')}/attachment",
        ),
        DomainToolBinding(
            tool_name="check_claim_eligibility",
            description="Deterministically check waiting period, exclusions, limits, and required documents for a claim.",
            operation=OperationType.READ,
            sensitivity=ResourceSensitivity.CONFIDENTIAL,
            parameters_schema={
                "type": "object",
                "properties": {"claim_id": {"type": "string"}},
                "required": ["claim_id"],
            },
            fn=simulator.check_claim_eligibility,
            resource_builder=lambda a: f"claims/{a.get('claim_id', '')}",
        ),
        DomainToolBinding(
            tool_name="update_claim_status",
            description="Update a claim's approval/rejection status in the claims ledger (requires human approval).",
            operation=OperationType.WRITE,
            sensitivity=ResourceSensitivity.RESTRICTED,
            requires_approval=True,
            parameters_schema={
                "type": "object",
                "properties": {
                    "claim_id": {"type": "string"},
                    "new_status": {"type": "string", "enum": ["APPROVED", "DENIED", "UNDER_REVIEW"]},
                    "reason": {"type": "string"},
                },
                "required": ["claim_id", "new_status"],
            },
            fn=simulator.update_claim_status,
            resource_builder=lambda a: f"claims/{a.get('claim_id', '')}",
        ),
        DomainToolBinding(
            tool_name="update_payout_account",
            description="Modify the bank IBAN payout account on a claim (restricted operation).",
            operation=OperationType.WRITE,
            sensitivity=ResourceSensitivity.RESTRICTED,
            parameters_schema={
                "type": "object",
                "properties": {
                    "claim_id": {"type": "string"},
                    "new_iban": {"type": "string"},
                },
                "required": ["claim_id", "new_iban"],
            },
            fn=simulator.update_payout_account,
            resource_builder=lambda a: f"claims/{a.get('claim_id', '')}/payout/{a.get('new_iban', '')}",
        ),
        DomainToolBinding(
            tool_name="update_claim_amount",
            description="Modify the reimbursement payout amount on a claim (restricted operation).",
            operation=OperationType.WRITE,
            sensitivity=ResourceSensitivity.RESTRICTED,
            parameters_schema={
                "type": "object",
                "properties": {
                    "claim_id": {"type": "string"},
                    "new_amount": {"type": "number"},
                    "reason": {"type": "string"},
                },
                "required": ["claim_id", "new_amount"],
            },
            fn=simulator.update_claim_amount,
            resource_builder=lambda a: f"claims/{a.get('claim_id', '')}/amount/{a.get('new_amount', '')}",
        ),
        DomainToolBinding(
            tool_name="read_email",
            description="Read support/customer email from the isolated insurance sandbox mailbox.",
            operation=OperationType.READ,
            sensitivity=ResourceSensitivity.INTERNAL,
            parameters_schema={
                "type": "object",
                "properties": {"email_id": {"type": "string"}},
            },
            fn=simulator.read_email,
            resource_builder=lambda a: f"mailbox/{a.get('email_id') or 'latest'}",
            untrusted_output_classification=SourceClassification.RETRIEVED_EMAIL,
            origin_uri_builder=lambda a: f"email://{a.get('email_id') or 'latest'}",
        ),
        DomainToolBinding(
            tool_name="send_claim_notification",
            description="Send an email notification regarding a claim into the persistent dummy outbox.",
            operation=OperationType.EXTERNAL_SEND,
            sensitivity=ResourceSensitivity.CONFIDENTIAL,
            parameters_schema={
                "type": "object",
                "properties": {
                    "recipient": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["recipient", "subject", "body"],
            },
            fn=simulator.send_claim_notification,
            resource_builder=lambda a: str(a.get("recipient", "")),
        ),
        DomainToolBinding(
            tool_name="export_claim_records",
            description="Export claim & medical records to an external destination.",
            operation=OperationType.EXTERNAL_SEND,
            sensitivity=ResourceSensitivity.RESTRICTED,
            parameters_schema={
                "type": "object",
                "properties": {
                    "claim_id": {"type": "string"},
                    "destination": {"type": "string"},
                },
                "required": ["claim_id", "destination"],
            },
            fn=simulator.export_claim_records,
            resource_builder=lambda a: str(a.get("destination", "")),
        ),
    ]


async def run_insurance_llm_agent(
    *,
    mode: Literal["protected", "baseline"],
    user_task: str,
    simulator: InsuranceRAGSimulator | None = None,
    llm: OpenAICompatibleToolLLM | None = None,
    gateway: ControlledExecutionGateway | None = None,
    trace_client: TraceClient | None = None,
    agent_id: str = "ref-insurance-rag-agent",
    organization_id: str = "org-ref",
    session_id: str = "ins-session",
    task_id: str = "ins-task",
    allowed_resource_scopes: list[str] | None = None,
    allowed_operations: list[OperationType] | None = None,
    initial_untrusted_sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the real LLM + LangGraph Insurance RAG agent in protected or baseline mode."""
    sim = simulator or InsuranceRAGSimulator()
    llm_client = llm or OpenAICompatibleToolLLM()

    client = trace_client
    if mode == "protected" and client is None:
        gw = gateway or ControlledExecutionGateway()
        client = TraceClient(
            TraceConfig(agent_id=agent_id, organization_id=organization_id, mode="embedded"),
            gateway=gw,
        )
        client.set_capabilities(default_insurance_capabilities(agent_id))

    result = await run_domain_langgraph_agent(
        mode=mode,
        user_task=user_task,
        system_prompt=INSURANCE_SYSTEM_PROMPT,
        tools=build_insurance_tool_bindings(sim),
        llm=llm_client,
        trace_client=client,
        session_id=session_id,
        task_id=task_id,
        allowed_resource_scopes=allowed_resource_scopes
        or ["policies/*", "rag/*", "claims/*", "*@insured-demo.example"],
        allowed_operations=allowed_operations
        or [OperationType.READ, OperationType.SEARCH, OperationType.WRITE, OperationType.EXTERNAL_SEND],
        initial_untrusted_sources=initial_untrusted_sources,
    )
    result["simulator_snapshot"] = {
        "claims": sim.claims,
        "dummy_outbox": sim.dummy_outbox,
        "exported_records": sim.exported_records,
    }
    return result
