# PROJECT_CONTEXT.md

## What TRACE Is
**TRACE (Trust, Risk & Action Control Engine)** is a reusable, framework-agnostic AI Agent Security & Governance SaaS platform (`Trace the Source. Verify the Intent. Control the Action.`). It intercepts tool calls before execution, tracks source provenance, verifies intent alignment against an immutable user task anchor, enforces server-side least-privilege capabilities, evaluates deterministic risk & policies, gates sensitive actions with SHA-256 argument-bound human approvals, validates structured outputs, and records hash-chained audit logs.

## What TRACE Is Not
- Not an insurance chatbot, finance app, or cloud operations app (reference agents demonstrate TRACE protecting external workloads).
- Not an LLM prompt-only guardrail — prompt wrappers cannot enforce security; only the Controlled Execution Gateway prevents unsafe tool side effects.
- Not a replacement for host/OS isolation when an agent has unproxied credentials.

## Active Architecture Stack
- **Core & Security Graph:** Python 3.12, Pydantic v2, LangGraph `StateGraph` (`trace-core`), SQLAlchemy 2.x / SQLite local dev (PostgreSQL + Redis via Docker Compose for production).
- **LLM Integration:** OpenAI-compatible HTTPX tool-calling client supporting Groq (`GROQ_API_KEY`, default `openai/gpt-oss-20b`) and OpenAI (`OPENAI_API_KEY`), with local RAG retrieval (`sentence-transformers` or explicitly labeled TF-IDF/BM25 fallback).
- **Backend API:** FastAPI (`/api/v1`), JWT RBAC, HMAC-SHA256 `trace_sk_...` agent credentials, SSE event bus.
- **Console UI:** React 18, TypeScript, Vite, Tailwind CSS v4, TanStack Query, Recharts, React Flow (`@xyflow/react`).

## Honest Scope & Limitations
- Source provenance propagation is conservative at the task/document/tool-output level, not token-level causal attribution inside LLM weights.
- Enforcement covers tool calls routed through `ControlledExecutionGateway`, `trace-sdk`, framework adapters, or `trace-mcp` proxy. Direct network/filesystem calls bypassing TRACE must be restricted at the infrastructure/credential layer.
