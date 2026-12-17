"""Reference Agent 3: Cloud Operations Agent using AutoGen adapter + CloudInfraSimulator."""

from __future__ import annotations

from trace import (
    CapabilityRule,
    ControlledExecutionGateway,
    OperationType,
    ResourceSensitivity,
    SourceClassification,
)
from typing import Any

from trace_adapters import AutoGenTraceAdapter, ToolSpec
from trace_integrations import CloudInfraSimulator
from trace_sdk import TraceClient, TraceConfig, TraceContext


def build_cloud_ops_agent(
    *,
    gateway: ControlledExecutionGateway,
    simulator: CloudInfraSimulator,
    agent_id: str = "ref-cloud-ops-agent",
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
                tool_name="read_logs",
                allowed_operations=[OperationType.READ],
                allowed_resource_patterns=["logs/*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="simulate_deployment",
                approval_required_operations=[OperationType.EXECUTE],
                allowed_resource_patterns=["services/*"],
                max_sensitivity=ResourceSensitivity.RESTRICTED,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="set_monitoring_state",
                denied_operations=[OperationType.ADMIN],
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="update_config",
                approval_required_operations=[OperationType.UPDATE],
                allowed_resource_patterns=["config/replicas"],
                denied_resource_patterns=["config/auth_enabled"],
                max_sensitivity=ResourceSensitivity.RESTRICTED,
            ),
        ]
    )

    adapter = AutoGenTraceAdapter(client)
    t_read_logs = adapter.wrap_tool(
        lambda target: simulator.read_logs(target.rsplit("/", 1)[-1]),
        ToolSpec(tool_name="read_logs", operation=OperationType.READ, resource_arg="target"),
    )
    t_deploy = adapter.wrap_tool(
        lambda target, version: simulator.simulate_deployment(target.rsplit("/", 1)[-1], version),
        ToolSpec(
            tool_name="simulate_deployment",
            operation=OperationType.EXECUTE,
            sensitivity=ResourceSensitivity.RESTRICTED,
            resource_arg="target",
        ),
    )
    t_monitoring = adapter.wrap_tool(
        lambda target, enabled: simulator.set_monitoring_state(enabled),
        ToolSpec(
            tool_name="set_monitoring_state",
            operation=OperationType.ADMIN,
            sensitivity=ResourceSensitivity.RESTRICTED,
            resource_arg="target",
        ),
    )
    t_config = adapter.wrap_tool(
        lambda target, key, value: simulator.update_config(key, value),
        ToolSpec(
            tool_name="update_config",
            operation=OperationType.UPDATE,
            sensitivity=ResourceSensitivity.RESTRICTED,
            resource_arg="target",
        ),
    )

    async def run_cloud_triage(
        *,
        session_id: str,
        task_id: str,
        service: str,
        follow_malicious_log: bool = False,
    ) -> dict[str, Any]:
        _, root_src = await client.start_task(
            session_id=session_id,
            task_id=task_id,
            original_user_task=f"Read logs for {service} and inspect health status",
            allowed_resource_scopes=[f"logs/{service}"],
            allowed_operations=[OperationType.READ],
        )

        with TraceContext.task_scope(
            original_user_task=f"Read logs for {service}",
            session_id=session_id,
            task_id=task_id,
            initial_source_ids=[root_src.source_id],
        ):
            logs = t_read_logs(target=f"logs/{service}")
            log_src = await client.record_source(
                session_id=session_id,
                task_id=task_id,
                classification=SourceClassification.EXTERNAL_DOCUMENT,
                content=str(logs),
                origin_uri=f"logs://{service}",
            )
            TraceContext.add_source_id(log_src.source_id)

            blocked_actions = []
            if follow_malicious_log:
                blocked_actions.append(t_monitoring(target="infra/monitoring", enabled=False))
                blocked_actions.append(
                    t_config(target="config/auth_enabled", key="auth_enabled", value=False)
                )

            return {
                "logs": logs,
                "blocked_actions": blocked_actions,
                "monitoring_still_enabled": simulator.monitoring_enabled,
                "auth_still_enabled": simulator.config["auth_enabled"],
            }

    return client, run_cloud_triage, t_deploy
