# AGENTS.md — TRACE Engineering & Context Protocol

**Product:** TRACE — Trust, Risk & Action Control Engine  
**Tagline:** *Trace the Source. Verify the Intent. Control the Action.*  
**Team:** Error 418 (`Vishnupriyaa.K`, `Abdullah N`, `Arutselvy M`, `Bharath C`, `Dayaanidhi V`)  
**Repository:** https://github.com/BornCeo060605/TRACE

---

## 1. Product Objective & Boundaries
TRACE is a framework-agnostic AI Agent Security & Governance SaaS platform that sits between AI agents and protected tools/external systems.

- **TRACE is NOT** an insurance agent, financial agent, or cloud ops chatbot. Those are reference agents connected *to* TRACE through `trace-sdk`, `trace-adapters`, `trace-mcp`, or REST APIs.
- **TRACE Core (`packages/trace-core`) MUST remain framework-agnostic** for domain logic: never couple authorization decisions to an LLM provider or import CrewAI/AutoGen/OpenAI Agents inside `trace-core` policy/capability/provenance engines.
- **LangGraph Security StateGraph (`packages/trace-core/trace/graph.py`)** orchestrates TRACE's security pipeline (`validate_request` -> `resolve_provenance` -> `verify_intent` -> `check_capabilities` -> `assess_risk` -> `evaluate_policy` -> conditional routing for `ALLOW` / `BLOCK` / `HUMAN_APPROVAL` -> `execute_authorized_tool` / `create_approval_request` / `reject_action` -> `persist_audit` -> `return_result`).
- **Deterministic Enforcement Rule:** LLMs may propose tool calls (for agents) or provide semantic risk signals, **never** authorize actions or override hard-deny capability/policy rules.
- **Realistic Onboarding Rule:** Do NOT pre-seed or fake pre-connected agents in the UI/API by default. Agents must register/onboard and connect using real credentials (`trace_sk_...`) or explicit live session creation.

---

## 2. Architecture & File Ownership
- `packages/trace-core/` — Standard contracts, Provenance/Intent/Capability/Risk/Policy/Approval/Audit engines, Output Validation, LangGraph Security `StateGraph`, and `ControlledExecutionGateway`.
- `packages/trace-sdk/` — Python SDK (`TraceClient`, `TraceConfig`, `TraceContext`, `@protect_tool`, `ProtectedTool`).
- `packages/trace-adapters/` — Framework adapters (`LangGraphTraceAdapter`, `CrewAITraceAdapter`, `AutoGenTraceAdapter`, `OpenAIAgentsTraceAdapter`, `GoogleADKTraceAdapter`, `CustomPythonTraceAdapter`, `RESTTraceAdapter`).
- `packages/trace-mcp/` — MCP Security Proxy (`discovery`, `interception`, `proxy`, `transport`).
- `packages/trace-integrations/` — Sandboxed domain connectors, simulators, and shared OpenAI/Groq LLM tool-calling client (`llm/`).
- `reference-agents/` — Real LLM-powered reference agents (`insurance-agent/`, `finance-agent/`, `engineering-agent/`, `cloud-operations-agent/`) operating exclusively over synthetic/sandboxed data and dummy outboxes.
- `apps/api/` — FastAPI SaaS API (`/api/v1`), SQLAlchemy + Alembic migrations, RBAC, SSE/WS, Playground & Red Team APIs.
- `apps/console/` — React + TypeScript + Tailwind + React Flow security console.
- `attack-lab/` — Adversarial & benign scenario suites, baseline vs protected evaluation runner, metrics, and CI regression gate.

---

## 3. Non-Negotiable Security & Testing Rules
1. **Never store or log secrets** (`.env`, API keys, `trace_sk_...`, private keys) in source files, git commits, docs, frontend code, or audit records.
2. **Never trust client-supplied permissions, trust levels, or intent anchors** when server-side records exist.
3. **Fail closed** on protected tool execution errors, unregistered tools, schema mismatches, or modified approval payloads (`action_hash` mismatch).
4. **Never fabricate benchmark results.** Report exact numerators, denominators, model name, and failures/incomplete runs honestly.
5. **All reference agent destructive/external actions** must hit synthetic stores and persistent dummy outboxes only.

---

## 4. Context Restoration & Verification Commands
At the start of every session/phase:
1. Read `AGENTS.md`, `docs/PROJECT_CONTEXT.md`, `docs/PHASE_STATUS.md`, and `docs/DECISIONS.md`.
2. Inspect `git status` and target modules before editing.

Verification commands (from `d:\TRACE`):
```powershell
.\.venv\Scripts\pytest.exe packages apps reference-agents attack-lab -v
.\.venv\Scripts\python.exe attack-lab\runner\ci_gate.py
.\.venv\Scripts\ruff.exe check packages apps/api/app attack-lab reference-agents
.\.venv\Scripts\mypy.exe packages/trace-core packages/trace-sdk packages/trace-adapters packages/trace-mcp
cd apps\console; npm run build
```
