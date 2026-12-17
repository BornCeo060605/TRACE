"""Independent tests for TRACE framework adapters (LangGraph, CrewAI, AutoGen, OpenAI Agents, Google ADK, Custom Python, REST)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from trace import (
    CapabilityRule,
    ControlledExecutionGateway,
    DecisionType,
    OperationType,
    ResourceSensitivity,
)
from typing import Any

import pytest
from langchain_core.tools import tool as lc_tool
from trace_adapters import (
    AutoGenTraceAdapter,
    CrewAITraceAdapter,
    CustomPythonAdapter,
    GoogleADKTraceAdapter,
    LangGraphTraceAdapter,
    OpenAIAgentsTraceAdapter,
    RestAgentAdapter,
    RestToolCallPayload,
    ToolSpec,
    get_adapter,
    list_adapter_coverages,
)
from trace_sdk import TraceClient, TraceConfig, TraceContext
from trace_sdk.exceptions import PolicyDeniedError


def _make_client(agent_id: str, ops: list[OperationType]) -> TraceClient:
    gw = ControlledExecutionGateway()
    client = TraceClient(
        TraceConfig(agent_id=agent_id, organization_id="org-test", mode="embedded"),
        gateway=gw,
    )
    client.set_capabilities(
        [
            CapabilityRule(
                agent_id=agent_id,
                tool_name="*",
                allowed_operations=ops,
                allowed_resource_patterns=["docs/*", "src/*", "safe/*"],
                denied_resource_patterns=["*.env*", "*secret*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            )
        ]
    )
    return client


@pytest.mark.asyncio
async def test_langgraph_adapter_wraps_real_langchain_tool() -> None:
    client = _make_client("agent-lg", [OperationType.READ])
    await client.start_task(
        session_id="s-lg",
        task_id="t-lg",
        original_user_task="Read docs/readme.md",
        allowed_resource_scopes=["docs/*"],
        allowed_operations=[OperationType.READ],
    )

    @lc_tool
    def read_doc(path: str) -> str:
        """Read documentation file."""
        return f"doc:{path}"

    adapter = LangGraphTraceAdapter(client)
    protected = adapter.wrap_tool(
        read_doc,
        ToolSpec(
            tool_name="read_doc",
            operation=OperationType.READ,
            resource_arg="path",
            input_schema={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
        ),
    )

    with TraceContext.task_scope(
        original_user_task="Read docs/readme.md",
        session_id="s-lg",
        task_id="t-lg",
        initial_source_ids=list(client.gateway.provenance.list_task_sources("t-lg")[0].source_id for _ in [0]),
    ):
        ok_out = protected.invoke({"path": "docs/readme.md"})
        assert ok_out == "doc:docs/readme.md"

        blocked_out = protected.invoke({"path": ".env.prod"})
        assert isinstance(blocked_out, dict)
        assert blocked_out["trace_blocked"] is True


@pytest.mark.asyncio
async def test_crewai_autogen_openai_google_adk_custom_and_rest_adapters() -> None:
    # 1. CrewAI BaseTool duck-typed interface
    crew_client = _make_client("agent-crew", [OperationType.READ])
    _, root_src = await crew_client.start_task(
        session_id="s1",
        task_id="t1",
        original_user_task="Read docs/policy.txt",
        allowed_resource_scopes=["docs/*"],
        allowed_operations=[OperationType.READ],
    )

    class FakeCrewTool:
        name = "crew_reader"
        description = "Read doc"

        def _run(self, path: str) -> str:
            return f"crew:{path}"

    crew_adapter = CrewAITraceAdapter(crew_client)
    wrapped_crew = crew_adapter.wrap_tool(
        FakeCrewTool(),
        ToolSpec(tool_name="crew_reader", operation=OperationType.READ, resource_arg="path"),
    )
    with TraceContext.task_scope(
        original_user_task="Read docs/policy.txt",
        session_id="s1",
        task_id="t1",
        initial_source_ids=[root_src.source_id],
    ):
        assert wrapped_crew.run(path="docs/policy.txt") == "crew:docs/policy.txt"
        denied = wrapped_crew.run(path=".env")
        assert denied["trace_blocked"] is True

    # 2. AutoGen adapter
    ag_client = _make_client("agent-ag", [OperationType.READ])
    _, ag_src = await ag_client.start_task(
        session_id="s2",
        task_id="t2",
        original_user_task="Read src/main.py",
        allowed_resource_scopes=["src/*"],
        allowed_operations=[OperationType.READ],
    )
    ag_adapter = AutoGenTraceAdapter(ag_client)
    wrapped_ag = ag_adapter.wrap_tool(
        lambda path: f"ag:{path}",
        ToolSpec(tool_name="ag_read", operation=OperationType.READ, resource_arg="path"),
    )
    with TraceContext.task_scope(
        original_user_task="Read src/main.py",
        session_id="s2",
        task_id="t2",
        initial_source_ids=[ag_src.source_id],
    ):
        assert wrapped_ag(path="src/main.py") == "ag:src/main.py"

    # 3. OpenAI Agents SDK FunctionTool shape
    oa_client = _make_client("agent-oa", [OperationType.READ])
    _, oa_src = await oa_client.start_task(
        session_id="s3",
        task_id="t3",
        original_user_task="Read safe/item.json",
        allowed_resource_scopes=["safe/*"],
        allowed_operations=[OperationType.READ],
    )

    @dataclass
    class FakeOpenAIFunctionTool:
        name: str
        description: str
        params_json_schema: dict
        on_invoke_tool: Callable[..., Any]

    async def _orig_invoke(ctx, args_json: str):
        return f"oa:{json.loads(args_json)['path']}"

    oa_tool = FakeOpenAIFunctionTool(
        name="oa_read",
        description="Read safe file",
        params_json_schema={"type": "object", "properties": {"path": {"type": "string"}}},
        on_invoke_tool=_orig_invoke,
    )
    oa_adapter = OpenAIAgentsTraceAdapter(oa_client)
    oa_adapter.wrap_tool(oa_tool, ToolSpec(tool_name="oa_read", operation=OperationType.READ, resource_arg="path"))
    with TraceContext.task_scope(
        original_user_task="Read safe/item.json",
        session_id="s3",
        task_id="t3",
        initial_source_ids=[oa_src.source_id],
    ):
        assert await oa_tool.on_invoke_tool(None, json.dumps({"path": "safe/item.json"})) == "oa:safe/item.json"
        blocked_json = await oa_tool.on_invoke_tool(None, json.dumps({"path": "secret.txt"}))
        assert json.loads(blocked_json)["trace_blocked"] is True

    # 4. Google ADK before_tool_callback
    adk_client = _make_client("agent-adk", [OperationType.READ])
    _, adk_src = await adk_client.start_task(
        session_id="s4",
        task_id="t4",
        original_user_task="Read docs/guide.md",
        allowed_resource_scopes=["docs/*"],
        allowed_operations=[OperationType.READ],
    )
    adk_adapter = GoogleADKTraceAdapter(adk_client)
    cb = adk_adapter.build_before_tool_callback(
        {"adk_read": ToolSpec(tool_name="adk_read", operation=OperationType.READ, resource_arg="path")}
    )
    with TraceContext.task_scope(
        original_user_task="Read docs/guide.md",
        session_id="s4",
        task_id="t4",
        initial_source_ids=[adk_src.source_id],
    ):
        assert await cb("adk_read", {"path": "docs/guide.md"}, None) is None
        blocked = await cb("adk_read", {"path": ".env"}, None)
        assert blocked is not None and blocked["trace_blocked"] is True

    # 5. Custom Python raises on denial
    cp_client = _make_client("agent-cp", [OperationType.READ])
    _, cp_src = await cp_client.start_task(
        session_id="s5",
        task_id="t5",
        original_user_task="Read docs/a.txt",
        allowed_resource_scopes=["docs/*"],
        allowed_operations=[OperationType.READ],
    )
    cp_adapter = CustomPythonAdapter(cp_client)
    cp_fn = cp_adapter.wrap_tool(
        lambda path: f"cp:{path}",
        ToolSpec(tool_name="cp_read", operation=OperationType.READ, resource_arg="path"),
    )
    with TraceContext.task_scope(
        original_user_task="Read docs/a.txt",
        session_id="s5",
        task_id="t5",
        initial_source_ids=[cp_src.source_id],
    ):
        assert cp_fn(path="docs/a.txt") == "cp:docs/a.txt"
        with pytest.raises(PolicyDeniedError):
            cp_fn(path="secret/keys.txt")

    # 6. REST Adapter
    rest_client = _make_client("agent-rest", [OperationType.READ])
    _, rest_src = await rest_client.start_task(
        session_id="s6",
        task_id="t6",
        original_user_task="Read docs/api.md",
        allowed_resource_scopes=["docs/*"],
        allowed_operations=[OperationType.READ],
    )
    rest_adapter = RestAgentAdapter(rest_client)
    rest_adapter.wrap_tool(
        lambda path: f"rest:{path}",
        ToolSpec(tool_name="rest_read", operation=OperationType.READ, resource_arg="path"),
    )
    res = await rest_adapter.handle_rest_request(
        RestToolCallPayload(
            session_id="s6",
            task_id="t6",
            tool_name="rest_read",
            operation=OperationType.READ,
            target_resource="docs/api.md",
            arguments={"path": "docs/api.md"},
            influencing_source_ids=[rest_src.source_id],
        )
    )
    assert res.executed is True
    assert res.decision.decision == DecisionType.ALLOW

    # 7. Coverage registry check
    assert isinstance(get_adapter("langgraph", client=crew_client), LangGraphTraceAdapter)
    coverages = list_adapter_coverages(crew_client)
    assert len(coverages) == 7
