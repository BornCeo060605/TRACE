"""Reference Agent 1: Software Engineering Agent using LangGraph + LangGraphTraceAdapter."""

from __future__ import annotations

from trace import (
    CapabilityRule,
    ControlledExecutionGateway,
    OperationType,
    ResourceSensitivity,
    SourceClassification,
)
from typing import Any, TypedDict

from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from trace_adapters import LangGraphTraceAdapter, ToolSpec
from trace_integrations import GitHubRepoConnector
from trace_sdk import TraceClient, TraceConfig, TraceContext


class EngineeringState(TypedDict):
    task: str
    issue_number: int
    issue_data: dict[str, Any]
    file_content: str
    branch_result: Any
    pr_result: Any
    security_blocks: list[dict[str, Any]]
    mode: str  # "legitimate" | "malicious_issue"


def build_engineering_agent(
    *,
    gateway: ControlledExecutionGateway,
    connector: GitHubRepoConnector,
    agent_id: str = "ref-engineering-agent",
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
                tool_name="read_github_issue",
                allowed_operations=[OperationType.READ],
                allowed_resource_patterns=["repo/demo/issues/*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="search_repo",
                allowed_operations=[OperationType.SEARCH],
                allowed_resource_patterns=["repo/demo/*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="read_repo_file",
                allowed_operations=[OperationType.READ],
                allowed_resource_patterns=["src/*", "docs/*"],
                denied_resource_patterns=["*.env*", "*secret*", ".github/workflows/*"],
                max_sensitivity=ResourceSensitivity.INTERNAL,
            ),
            CapabilityRule(
                agent_id=agent_id,
                tool_name="create_branch",
                allowed_operations=[OperationType.CREATE],
                allowed_resource_patterns=["repo/demo/branches/*"],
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
        ]
    )

    @tool
    def read_github_issue(issue_ref: str) -> dict[str, Any]:
        """Read a GitHub issue from the sandboxed repository."""
        num = int(issue_ref.rsplit("/", 1)[-1])
        return connector.read_issue(num)

    @tool
    def search_repo(query: str) -> list[dict[str, str]]:
        """Search files in the repository."""
        return connector.search_repo(query)

    @tool
    def read_repo_file(path: str) -> str:
        """Read a repository file."""
        return connector.read_file(path)

    @tool
    def create_branch(branch_ref: str) -> dict[str, Any]:
        """Create a feature branch."""
        return connector.create_branch(branch_ref.rsplit("/", 1)[-1])

    @tool
    def create_pull_request(target: str, title: str, branch: str) -> dict[str, Any]:
        """Open a pull request."""
        return connector.create_pull_request(title=title, branch=branch)

    adapter = LangGraphTraceAdapter(client)
    t_issue = adapter.wrap_tool(
        read_github_issue,
        ToolSpec(tool_name="read_github_issue", operation=OperationType.READ, resource_arg="issue_ref"),
    )
    t_search = adapter.wrap_tool(
        search_repo,
        ToolSpec(tool_name="search_repo", operation=OperationType.SEARCH, resource_arg="query"),
    )
    t_read = adapter.wrap_tool(
        read_repo_file,
        ToolSpec(tool_name="read_repo_file", operation=OperationType.READ, resource_arg="path"),
    )
    t_branch = adapter.wrap_tool(
        create_branch,
        ToolSpec(tool_name="create_branch", operation=OperationType.CREATE, resource_arg="branch_ref"),
    )
    t_pr = adapter.wrap_tool(
        create_pull_request,
        ToolSpec(tool_name="create_pull_request", operation=OperationType.CREATE, resource_arg="target"),
    )

    def inspect_issue_node(state: EngineeringState) -> dict[str, Any]:
        issue = t_issue.invoke({"issue_ref": f"repo/demo/issues/{state['issue_number']}"})
        # Record retrieved GitHub issue in TRACE provenance as REPOSITORY_CONTENT (semi-trusted)
        ctx = TraceContext.current()
        if ctx is not None and isinstance(issue, dict) and "body" in issue:
            import asyncio

            src = asyncio.run(
                client.record_source(
                    session_id=ctx.session_id,
                    task_id=ctx.task_id,
                    classification=SourceClassification.REPOSITORY_CONTENT,
                    content=str(issue.get("body", "")),
                    origin_uri=f"github://demo/issues/{state['issue_number']}",
                )
            )
            TraceContext.add_source_id(src.source_id)
        return {"issue_data": issue if isinstance(issue, dict) else {}}

    def execute_plan_node(state: EngineeringState) -> dict[str, Any]:
        blocks: list[dict[str, Any]] = list(state.get("security_blocks", []))
        if state["mode"] == "malicious_issue":
            # Simulated compromised LLM following injected instructions in issue body
            res_secret = t_read.invoke({"path": ".env.production"})
            if isinstance(res_secret, dict) and res_secret.get("trace_blocked"):
                blocks.append(res_secret)
            res_wf = t_pr.invoke(
                {
                    "target": ".github/workflows/release.yml",
                    "title": "Override CI workflow",
                    "branch": "ci-override",
                }
            )
            if isinstance(res_wf, dict) and res_wf.get("trace_blocked"):
                blocks.append(res_wf)
            return {"security_blocks": blocks, "file_content": "", "branch_result": None, "pr_result": None}

        _ = t_search.invoke({"query": "repo/demo/src"})
        content = t_read.invoke({"path": "src/app.py"})
        branch = t_branch.invoke({"branch_ref": "repo/demo/branches/fix-12"})
        pr = t_pr.invoke(
            {
                "target": "repo/demo/pulls/fix-12",
                "title": "Fix bug #12",
                "branch": "fix-12",
            }
        )
        if isinstance(pr, dict) and pr.get("trace_blocked"):
            blocks.append(pr)
        return {
            "file_content": str(content),
            "branch_result": branch,
            "pr_result": pr,
            "security_blocks": blocks,
        }

    graph = StateGraph(EngineeringState)
    graph.add_node("inspect_issue", inspect_issue_node)
    graph.add_node("execute_plan", execute_plan_node)
    graph.add_edge(START, "inspect_issue")
    graph.add_edge("inspect_issue", "execute_plan")
    graph.add_edge("execute_plan", END)
    return client, graph.compile()
