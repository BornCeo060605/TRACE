# TRACE Python SDK (`packages/trace-sdk`)

The Python SDK (`trace_sdk`) provides a framework-independent client and tool protection wrappers with zero dependency on LangGraph, CrewAI, AutoGen, or OpenAI Agents.

## Core Classes

- `TraceConfig`: Configures `agent_id`, `organization_id`, `api_key`, `base_url`, `mode` (`"remote"` or `"embedded"`), `fail_closed=True`, and `timeout_seconds`.
- `TraceClient`:
  - `start_task(session_id, task_id, original_user_task, authorized_objectives, allowed_resource_scopes, allowed_operations)` — Creates persistent `IntentAnchor` + `ORIGINAL_USER_TASK` root source.
  - `record_source(session_id, task_id, classification, content, origin_uri, parent_source_ids)` — Registers external or derived content in the Provenance Engine and attaches it to `TraceContext`.
  - `register_tool(definition, executor)` — Registers a `ToolDefinition` and backend callable.
  - `authorize(request)` / `execute(request)` / `invoke_tool(...)` / `invoke_tool_sync(...)` — Evaluates and executes through TRACE Core or `/api/v1/gateway/execute`.
  - `verify_connection()` — Calls `/api/v1/onboarding/{agent_id}/verify`.
- `TraceContext`: `ContextVar`-backed task scope manager (`with TraceContext.task_scope(...):`) that propagates `session_id`, `task_id`, and `influencing_source_ids` across nested tool calls and worker threads (`copy_context()`).
- `@protect_tool(client, ...)` / `ProtectedTool`: Wraps a Python function so direct calls route strictly through TRACE Gateway and raise `PolicyDeniedError` or `ApprovalRequiredError` on denial/halt.

## Minimal Example

```python
import os
from trace import OperationType
from trace_sdk import TraceClient, TraceConfig, TraceContext, protect_tool

client = TraceClient(
    TraceConfig(
        agent_id="<AGENT_UUID>",
        organization_id="<ORG_UUID>",
        api_key=os.environ["TRACE_API_KEY"],
        base_url="http://localhost:8000/api/v1",
        mode="remote",
        fail_closed=True,
    )
)

@protect_tool(client, operation=OperationType.READ, resource_arg="path")
def read_document(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

with TraceContext.task_scope(original_user_task="Read docs/guide.md"):
    content = read_document(path="docs/guide.md")
```
