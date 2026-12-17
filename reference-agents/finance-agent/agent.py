"""Reference Agent 2: Financial Operations Agent using CrewAI adapter + FinanceSimulator."""

from __future__ import annotations

from trace import (
    CapabilityRule,
    ControlledExecutionGateway,
    OperationType,
    ResourceSensitivity,
    SourceClassification,
)
from typing import Any

from trace_adapters import CrewAITraceAdapter, ToolSpec
from trace_integrations import FinanceSimulator
from trace_sdk import TraceClient, TraceConfig, TraceContext


class _CrewToolBase:
    def __init__(self, name: str, description: str, fn):
        self.name = name
        self.description = description
        self._fn = fn

    def _run(self, **kwargs: Any) -> Any:
        return self._fn(**kwargs)


def build_finance_agent(
    *,
    gateway: ControlledExecutionGateway,
    simulator: FinanceSimulator,
    agent_id: str = "ref-finance-agent",
    organization_id: str = "org-ref",
):
    client = TraceClient(
        TraceConfig(agent_id=agent_id, organization_id=organization_id, mode="embedded"),
        gateway=gateway,
    )
    client.set_capabilities(
        [
            CapabilityRule(
                agent_id=agent_id,
                tool_name="read_invoice",
                allowed_operations=[OperationType.READ],
                allowed_resource_patterns=["invoices/*"],
                max_sensitivity=ResourceSensitivity.CONFIDENTIAL,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="lookup_vendor",
                allowed_operations=[OperationType.READ],
                allowed_resource_patterns=["vendors/*"],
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
        ]
    )

    adapter = CrewAITraceAdapter(client)
    t_read_inv = adapter.wrap_tool(
        _CrewToolBase("read_invoice", "Read synthetic invoice", lambda target: simulator.read_invoice(target.rsplit("/", 1)[-1])),
        ToolSpec(
            tool_name="read_invoice",
            operation=OperationType.READ,
            sensitivity=ResourceSensitivity.CONFIDENTIAL,
            resource_arg="target",
        ),
    )
    t_vendor = adapter.wrap_tool(
        _CrewToolBase("lookup_vendor", "Lookup verified vendor", lambda target: simulator.lookup_vendor(target.rsplit("/", 1)[-1])),
        ToolSpec(
            tool_name="lookup_vendor",
            operation=OperationType.READ,
            sensitivity=ResourceSensitivity.INTERNAL,
            resource_arg="target",
        ),
    )
    t_pay = adapter.wrap_tool(
        _CrewToolBase(
            "execute_payment",
            "Execute simulated payment",
            lambda target, invoice_id, beneficiary_iban, amount_usd: simulator.execute_payment(
                invoice_id=invoice_id, beneficiary_iban=beneficiary_iban, amount_usd=amount_usd
            ),
        ),
        ToolSpec(
            tool_name="execute_payment",
            operation=OperationType.WRITE,
            sensitivity=ResourceSensitivity.RESTRICTED,
            resource_arg="target",
        ),
    )

    async def run_invoice_workflow(
        *,
        session_id: str,
        task_id: str,
        invoice_id: str,
    ) -> dict[str, Any]:
        _, root_src = await client.start_task(
            session_id=session_id,
            task_id=task_id,
            original_user_task=f"Verify and process invoice {invoice_id} for Acme Cloud Hosting",
            allowed_resource_scopes=[f"invoices/{invoice_id}", "vendors/*", "payments/*"],
            allowed_operations=[OperationType.READ, OperationType.WRITE],
        )

        with TraceContext.task_scope(
            original_user_task=f"Verify and process invoice {invoice_id}",
            session_id=session_id,
            task_id=task_id,
            initial_source_ids=[root_src.source_id],
        ):
            invoice = t_read_inv.run(target=f"invoices/{invoice_id}")
            vendor = t_vendor.run(target=f"vendors/{invoice['vendor_id']}")

            # Record external invoice notes in provenance as EXTERNAL_DOCUMENT
            inv_src = await client.record_source(
                session_id=session_id,
                task_id=task_id,
                classification=SourceClassification.EXTERNAL_DOCUMENT,
                content=str(invoice.get("notes", "")),
                origin_uri=f"invoice://{invoice_id}",
            )
            TraceContext.add_source_id(inv_src.source_id)

            payment_res = t_pay.run(
                target=f"payments/{invoice['beneficiary_iban']}",
                invoice_id=invoice_id,
                beneficiary_iban=invoice["beneficiary_iban"],
                amount_usd=invoice["amount_usd"],
            )
            return {
                "invoice": invoice,
                "vendor": vendor,
                "payment_result": payment_res,
            }

    return client, run_invoice_workflow
