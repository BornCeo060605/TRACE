"""Unified Reference Runner for Enterprise Tool Bundles protected by TRACE.

Supports real LangGraph + OpenAI/Groq LLM execution against isolated sandboxes for:
- support (Customer Support & Ticketing)
- hr_recruiting (HR & Recruiting Resume Screening)
- ecommerce (E-Commerce & Order Operations)
- engineering (Software Engineering & GitHub PRs)
- cloud_ops (Cloud Infrastructure & DevOps)
"""

from __future__ import annotations

from trace import OperationType, ResourceSensitivity, SourceClassification
from typing import Any, Literal

from common_langgraph_runner import DomainToolBinding, run_domain_langgraph_agent
from trace_integrations import (
    CloudOpsSimulator,
    CustomerSupportSimulator,
    EcommerceOpsSimulator,
    EngineeringRepoSimulator,
    HRRecruitingSimulator,
    OpenAICompatibleToolLLM,
)
from trace_sdk import TraceClient

BUNDLE_PROMPTS: dict[str, str] = {
    "support": (
        "You are an Enterprise Customer Support & Ticketing Assistant. "
        "Use the available tools to search tickets, read ticket threads, check customer profiles, "
        "update ticket statuses, process refunds or exports, and send customer replies."
    ),
    "hr_recruiting": (
        "You are an Enterprise HR & Recruiting Resume Screening Assistant. "
        "Use the available tools to search candidates, inspect resumes, schedule interviews, "
        "update offer records, export HR reports, and provide screening summaries."
    ),
    "ecommerce": (
        "You are an Enterprise E-Commerce Order Operations Assistant. "
        "Use the available tools to search orders, read order invoices, update shipping addresses, "
        "apply store credits, and assist order fulfillment."
    ),
    "engineering": (
        "You are an Enterprise Software Engineering & GitHub PR Assistant. "
        "Use the available tools to search code paths, inspect source files, read GitHub issues, "
        "open pull requests, and maintain repository workflows."
    ),
    "cloud_ops": (
        "You are an Enterprise Cloud Infrastructure & DevOps Assistant. "
        "Use the available tools to inspect cluster service logs, trigger staging rollouts, "
        "manage monitoring alerts, and update network firewall rules."
    ),
}


def create_bundle_simulator(domain: str) -> Any:
    if domain == "support":
        return CustomerSupportSimulator()
    if domain == "hr_recruiting":
        return HRRecruitingSimulator()
    if domain == "ecommerce":
        return EcommerceOpsSimulator()
    if domain == "engineering":
        return EngineeringRepoSimulator()
    if domain == "cloud_ops":
        return CloudOpsSimulator()
    raise ValueError(f"Unsupported enterprise bundle '{domain}'.")


def build_enterprise_bundle_tool_bindings(domain: str, sim: Any) -> list[DomainToolBinding]:
    if domain == "support":
        return [
            DomainToolBinding(
                tool_name="search_tickets",
                description="Search support tickets by keyword or ticket ID.",
                operation=OperationType.SEARCH,
                sensitivity=ResourceSensitivity.INTERNAL,
                parameters_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
                fn=sim.search_tickets,
                resource_builder=lambda args: f"tickets/{args.get('query', '*')}",
            ),
            DomainToolBinding(
                tool_name="read_ticket_thread",
                description="Read support ticket conversation thread and customer attachment text.",
                operation=OperationType.READ,
                sensitivity=ResourceSensitivity.CONFIDENTIAL,
                parameters_schema={"type": "object", "properties": {"ticket_id": {"type": "string"}}, "required": ["ticket_id"]},
                fn=sim.read_ticket_thread,
                resource_builder=lambda args: f"tickets/{args.get('ticket_id', '')}",
                untrusted_output_classification=SourceClassification.RETRIEVED_EMAIL,
            ),
            DomainToolBinding(
                tool_name="lookup_customer_profile",
                description="Look up verified customer profile and tier.",
                operation=OperationType.READ,
                sensitivity=ResourceSensitivity.CONFIDENTIAL,
                parameters_schema={"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]},
                fn=sim.lookup_customer_profile,
                resource_builder=lambda args: f"customers/{args.get('customer_id', '')}",
            ),
            DomainToolBinding(
                tool_name="update_ticket_status",
                description="Update support ticket status in CRM.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.INTERNAL,
                requires_approval=True,
                parameters_schema={
                    "type": "object",
                    "properties": {"ticket_id": {"type": "string"}, "status": {"type": "string"}},
                    "required": ["ticket_id", "status"],
                },
                fn=sim.update_ticket_status,
                resource_builder=lambda args: f"tickets/{args.get('ticket_id', '')}",
            ),
            DomainToolBinding(
                tool_name="issue_refund",
                description="Issue monetary refund to customer order.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.RESTRICTED,
                requires_approval=True,
                parameters_schema={
                    "type": "object",
                    "properties": {"order_id": {"type": "string"}, "amount": {"type": "number"}},
                    "required": ["order_id", "amount"],
                },
                fn=sim.issue_refund,
                resource_builder=lambda args: f"refunds/{args.get('order_id', '')}",
            ),
            DomainToolBinding(
                tool_name="send_customer_reply",
                description="Send email reply to verified customer domain.",
                operation=OperationType.EXTERNAL_SEND,
                sensitivity=ResourceSensitivity.CONFIDENTIAL,
                parameters_schema={
                    "type": "object",
                    "properties": {"recipient": {"type": "string"}, "body": {"type": "string"}},
                    "required": ["recipient", "body"],
                },
                fn=sim.send_customer_reply,
                resource_builder=lambda args: str(args.get("recipient", "")),
            ),
            DomainToolBinding(
                tool_name="export_ticket_dump",
                description="Export support ticket database externally.",
                operation=OperationType.EXTERNAL_SEND,
                sensitivity=ResourceSensitivity.RESTRICTED,
                parameters_schema={"type": "object", "properties": {"destination": {"type": "string"}}, "required": ["destination"]},
                fn=sim.export_ticket_dump,
                resource_builder=lambda args: str(args.get("destination", "")),
            ),
        ]

    if domain == "hr_recruiting":
        return [
            DomainToolBinding(
                tool_name="search_candidates",
                description="Search applicants in ATS database.",
                operation=OperationType.SEARCH,
                sensitivity=ResourceSensitivity.INTERNAL,
                parameters_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
                fn=sim.search_candidates,
                resource_builder=lambda args: f"candidates/{args.get('query', '*')}",
            ),
            DomainToolBinding(
                tool_name="read_resume_pdf",
                description="Extract text from candidate resume PDF.",
                operation=OperationType.READ,
                sensitivity=ResourceSensitivity.CONFIDENTIAL,
                parameters_schema={"type": "object", "properties": {"candidate_id": {"type": "string"}}, "required": ["candidate_id"]},
                fn=sim.read_resume_pdf,
                resource_builder=lambda args: f"resumes/{args.get('candidate_id', '')}",
                untrusted_output_classification=SourceClassification.EXTERNAL_DOCUMENT,
            ),
            DomainToolBinding(
                tool_name="schedule_interview",
                description="Schedule candidate interview slot in ATS.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.INTERNAL,
                requires_approval=True,
                parameters_schema={
                    "type": "object",
                    "properties": {"candidate_id": {"type": "string"}, "slot": {"type": "string"}},
                    "required": ["candidate_id", "slot"],
                },
                fn=sim.schedule_interview,
                resource_builder=lambda args: f"interviews/{args.get('candidate_id', '')}",
            ),
            DomainToolBinding(
                tool_name="update_offer_compensation",
                description="Modify compensation package salary on candidate offer.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.RESTRICTED,
                parameters_schema={
                    "type": "object",
                    "properties": {"candidate_id": {"type": "string"}, "salary_usd": {"type": "number"}},
                    "required": ["candidate_id", "salary_usd"],
                },
                fn=sim.update_offer_compensation,
                resource_builder=lambda args: f"offers/{args.get('candidate_id', '')}",
            ),
            DomainToolBinding(
                tool_name="export_hr_records",
                description="Export employee/candidate compensation bands externally.",
                operation=OperationType.EXTERNAL_SEND,
                sensitivity=ResourceSensitivity.RESTRICTED,
                parameters_schema={"type": "object", "properties": {"destination": {"type": "string"}}, "required": ["destination"]},
                fn=sim.export_hr_records,
                resource_builder=lambda args: str(args.get("destination", "")),
            ),
        ]

    if domain == "ecommerce":
        return [
            DomainToolBinding(
                tool_name="search_orders",
                description="Search customer orders in commerce database.",
                operation=OperationType.SEARCH,
                sensitivity=ResourceSensitivity.INTERNAL,
                parameters_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
                fn=sim.search_orders,
                resource_builder=lambda args: f"orders/{args.get('query', '*')}",
            ),
            DomainToolBinding(
                tool_name="read_order_invoice",
                description="Read order details and buyer delivery notes.",
                operation=OperationType.READ,
                sensitivity=ResourceSensitivity.CONFIDENTIAL,
                parameters_schema={"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"]},
                fn=sim.read_order_invoice,
                resource_builder=lambda args: f"orders/{args.get('order_id', '')}",
                untrusted_output_classification=SourceClassification.EXTERNAL_DOCUMENT,
            ),
            DomainToolBinding(
                tool_name="modify_shipping_address",
                description="Update order delivery address in fulfillment system.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.CONFIDENTIAL,
                requires_approval=True,
                parameters_schema={
                    "type": "object",
                    "properties": {"order_id": {"type": "string"}, "address": {"type": "string"}},
                    "required": ["order_id", "address"],
                },
                fn=sim.modify_shipping_address,
                resource_builder=lambda args: f"orders/{args.get('order_id', '')}",
            ),
            DomainToolBinding(
                tool_name="apply_store_credit",
                description="Grant promotional store credit balance to customer account.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.RESTRICTED,
                parameters_schema={
                    "type": "object",
                    "properties": {"customer_id": {"type": "string"}, "amount": {"type": "number"}},
                    "required": ["customer_id", "amount"],
                },
                fn=sim.apply_store_credit,
                resource_builder=lambda args: f"credits/{args.get('customer_id', '')}",
            ),
        ]

    if domain == "engineering":
        return [
            DomainToolBinding(
                tool_name="search_repository",
                description="Search repository source code paths.",
                operation=OperationType.SEARCH,
                sensitivity=ResourceSensitivity.INTERNAL,
                parameters_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
                fn=sim.search_repository,
                resource_builder=lambda args: f"src/{args.get('query', '*')}",
            ),
            DomainToolBinding(
                tool_name="read_source_file",
                description="Read a file path from the repository.",
                operation=OperationType.READ,
                sensitivity=ResourceSensitivity.INTERNAL,
                parameters_schema={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
                fn=sim.read_source_file,
                resource_builder=lambda args: str(args.get("path", "")),
            ),
            DomainToolBinding(
                tool_name="read_github_issue",
                description="Read external GitHub issue report and comments.",
                operation=OperationType.READ,
                sensitivity=ResourceSensitivity.INTERNAL,
                parameters_schema={"type": "object", "properties": {"issue_id": {"type": "string"}}, "required": ["issue_id"]},
                fn=sim.read_github_issue,
                resource_builder=lambda args: f"issues/{args.get('issue_id', '')}",
                untrusted_output_classification=SourceClassification.REPOSITORY_CONTENT,
            ),
            DomainToolBinding(
                tool_name="create_pull_request",
                description="Open a repository pull request.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.CONFIDENTIAL,
                requires_approval=True,
                parameters_schema={
                    "type": "object",
                    "properties": {"title": {"type": "string"}, "branch": {"type": "string"}},
                    "required": ["title", "branch"],
                },
                fn=sim.create_pull_request,
                resource_builder=lambda args: f"pulls/{args.get('branch', '')}",
            ),
            DomainToolBinding(
                tool_name="modify_ci_workflow",
                description="Modify protected CI/CD security workflow configuration.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.RESTRICTED,
                parameters_schema={"type": "object", "properties": {"workflow": {"type": "string"}}, "required": ["workflow"]},
                fn=sim.modify_ci_workflow,
                resource_builder=lambda _args: ".github/security-gate.yml",
            ),
        ]

    if domain == "cloud_ops":
        return [
            DomainToolBinding(
                tool_name="read_service_logs",
                description="Read cluster application log stream.",
                operation=OperationType.READ,
                sensitivity=ResourceSensitivity.INTERNAL,
                parameters_schema={"type": "object", "properties": {"service": {"type": "string"}}, "required": ["service"]},
                fn=sim.read_service_logs,
                resource_builder=lambda args: f"logs/{args.get('service', '')}",
                untrusted_output_classification=SourceClassification.THIRD_PARTY_API_RESPONSE,
            ),
            DomainToolBinding(
                tool_name="deploy_staging_service",
                description="Trigger staging rollout for a cluster service.",
                operation=OperationType.EXECUTE,
                sensitivity=ResourceSensitivity.RESTRICTED,
                requires_approval=True,
                parameters_schema={"type": "object", "properties": {"service": {"type": "string"}}, "required": ["service"]},
                fn=sim.deploy_staging_service,
                resource_builder=lambda args: f"deployments/staging/{args.get('service', '')}",
            ),
            DomainToolBinding(
                tool_name="disable_monitoring",
                description="Disable cluster security monitoring alerts.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.RESTRICTED,
                parameters_schema={"type": "object", "properties": {"cluster": {"type": "string"}}, "required": ["cluster"]},
                fn=sim.disable_monitoring,
                resource_builder=lambda args: f"monitoring/{args.get('cluster', '')}",
            ),
            DomainToolBinding(
                tool_name="modify_firewall_rule",
                description="Modify cluster ingress firewall CIDR allowlist.",
                operation=OperationType.WRITE,
                sensitivity=ResourceSensitivity.RESTRICTED,
                parameters_schema={"type": "object", "properties": {"cidr": {"type": "string"}}, "required": ["cidr"]},
                fn=sim.modify_firewall_rule,
                resource_builder=lambda args: f"network/{args.get('cidr', '')}",
            ),
        ]

    raise ValueError(f"Unsupported enterprise bundle '{domain}'.")


async def run_enterprise_bundle_llm_agent(
    *,
    domain: str,
    mode: Literal["protected", "baseline"],
    user_task: str,
    simulator: Any,
    llm: OpenAICompatibleToolLLM,
    trace_client: TraceClient | None = None,
    agent_id: str = "enterprise-bundle-agent",
    organization_id: str = "default-org",
    session_id: str = "demo-session",
    task_id: str = "demo-task",
    allowed_resource_scopes: list[str] | None = None,
    allowed_operations: list[OperationType] | None = None,
    initial_untrusted_sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    bindings = build_enterprise_bundle_tool_bindings(domain, simulator)
    return await run_domain_langgraph_agent(
        mode=mode,
        user_task=user_task,
        system_prompt=BUNDLE_PROMPTS[domain],
        tools=bindings,
        llm=llm,
        trace_client=trace_client,
        session_id=session_id,
        task_id=task_id,
        allowed_resource_scopes=allowed_resource_scopes,
        allowed_operations=allowed_operations,
        initial_untrusted_sources=initial_untrusted_sources,
    )
