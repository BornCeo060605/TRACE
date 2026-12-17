# Framework Compatibility, MCP Proxy & Enforcement Boundaries

TRACE uses a modular adapter package (`packages/trace-adapters`) and a dedicated MCP proxy (`packages/trace-mcp`) with optional per-framework dependencies.

## Implemented Adapters

| Framework | Adapter Class | Integration Mechanism | Tested Scope |
| :--- | :--- | :--- | :--- |
| LangGraph / LangChain | `LangGraphTraceAdapter` | Wraps `langchain_core.tools.BaseTool` / `StructuredTool` & callables; tested with real `langgraph.graph.StateGraph` | Pre-tool interception, provenance capture, structured denials/approvals |
| CrewAI | `CrewAITraceAdapter` | Wraps CrewAI `BaseTool` (`run` / `_run`) interface | Pre-tool interception & structured denials/approvals |
| Microsoft AutoGen | `AutoGenTraceAdapter` | Wraps function tools, `create_executor_hook`, `register_function` | Pre-tool interception & structured denials/approvals |
| OpenAI Agents SDK | `OpenAIAgentsTraceAdapter` | Wraps `FunctionTool.on_invoke_tool(ctx, args_json)` & callables | Async pre-tool interception & JSON denial output |
| Google ADK | `GoogleADKTraceAdapter` | Implements `build_before_tool_callback(tool_specs)` matching ADK's `before_tool_callback(tool, args, tool_context)` + tool wrapper | Pre-tool authorization short-circuit |
| Custom Python | `CustomPythonAdapter` | Wraps Python callables / `@protect_tool` | Pre-tool interception & exception propagation |
| REST Agents | `RestAgentAdapter` | Translates `RestToolCallPayload` into `ActionRequest` | HTTP gateway authorization & execution |
| MCP Proxy | `MCPProxyServer` (`trace_mcp`) | Discovers upstream tools (`StdioMCPUpstreamClient` or custom transport), exposes `tools/list`, intercepts `tools/call`, records `MCP_TOOL_RESPONSE` provenance | Proxy-routed `tools/list` and `tools/call` |

## Honest Limitations & Required Infrastructure Controls

1. **In-Process Wrapping vs OS/Network Isolation**: Python tool wrappers only govern calls made through the wrapped tool object. If an agent runtime possesses raw API keys (e.g., `GITHUB_TOKEN`, AWS keys, DB passwords) in its environment and imports `requests` or `boto3` directly, an in-process Python wrapper cannot stop direct network calls.
   - **Required Production Control**: Remove privileged third-party credentials from the agent runtime and keep them exclusively inside the TRACE Controlled Execution Gateway or isolated backend workers, combined with container egress rules allowing outbound traffic only to TRACE.
2. **MCP Proxy Scope**: `MCPProxyServer` covers only `tools/list` and `tools/call` routed through the proxy. Direct connections from a downstream agent to an upstream MCP server are NOT governed unless the upstream server is bound to an internal network/stdio wrapper accessible only by TRACE MCP Proxy.
3. **Optional Framework Packages**: `langgraph`, `langchain-core`, and `mcp` are installed and tested directly in `.venv`. `crewai`, `autogen-agentchat`, `openai-agents`, and `google-adk` are modeled as optional extras (`pip install 'trace-adapters[...]'`) and verified against their exact runtime tool/callback contracts.
