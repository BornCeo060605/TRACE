# TRACE — Trust, Risk & Action Control Engine

**Trace the Source. Verify the Intent. Control the Action.**  
*One Framework. Any Agent. Every Action Governed.*

**TRACE** is an independent, framework-agnostic AI Agent Security & Governance SaaS platform that sits between AI agents and the tools, resources, and external systems they interact with.

---

## Architecture Overview

```text
AI Agent (LangGraph · CrewAI · AutoGen · OpenAI Agents · Google ADK · MCP · Custom Python · REST)
   │
   ▼  TRACE Adapter / SDK / MCP Proxy
   │  Translates tool calls + context into standard ActionRequests
   ▼
TRACE Core (Framework-Agnostic Security Engine)
   ├── 1. Source Intelligence   — Provenance DAG, trust classification & disguised injection detection
   ├── 2. Intent Intelligence   — Persistent IntentAnchor + hybrid semantic & deterministic scope check
   ├── 3. Authority Intelligence— Server-side least-privilege capabilities, read/write & path rules
   ├── 4. Risk & Policy Engine  — Versioned deterministic rules (ALLOW / BLOCK / HUMAN_APPROVAL)
   └── 5. Controlled Gateway    — Schema validation, fail-closed execution, SHA-256 bound approvals,
                                  secret redaction & hash-chained immutable audit log
```

---

## Repository Structure

```text
TRACE/
├── .github/workflows/       # CI/CD lint, typecheck, pytest & security regression gate
├── apps/
│   ├── api/                 # FastAPI SaaS backend, Alembic migrations (27 tables), RBAC, SSE/WS
│   └── console/             # React + TypeScript + Tailwind enterprise security console
├── packages/
│   ├── trace-core/          # Framework-agnostic security engine (zero LLM-framework imports)
│   ├── trace-sdk/           # Python SDK (TraceClient, TraceContext, @protect_tool, ProtectedTool)
│   ├── trace-adapters/      # LangGraph, CrewAI, AutoGen, OpenAI Agents, Google ADK, Python & REST
│   ├── trace-mcp/           # MCP Security Proxy (tool discovery, interception, provenance)
│   └── trace-integrations/  # Scoped filesystem, read-only SQLite, GitHub, allowlisted REST & simulators
├── reference-agents/        # Engineering (LangGraph), Finance (CrewAI) & Cloud Ops (AutoGen) demos
├── attack-lab/              # 18 custom scenarios + AgentDojo-compatible suites + CI regression gate
├── infrastructure/          # PostgreSQL, Redis & Prometheus configurations
├── scripts/                 # Live agent demo scripts (LangGraph, CrewAI Finance, AutoGen Cloud Ops)
├── docs/                    # Architecture, API, SDK, Adapters, Onboarding, Security & Threat Model
├── .env.example             # Safe environment template (no real secrets)
├── docker-compose.yml       # PostgreSQL, Redis, API & Console container stack
├── Makefile                 # Common install, migrate, lint, typecheck & test targets
└── pyproject.toml           # Workspace test, Ruff & MyPy configuration
```

---

## Key Capabilities

- **TRACE Triad**: Combines source provenance lineage (with taint propagation across derived summaries), persistent user-intent anchoring, and least-privilege capability authorization.
- **Controlled Execution Gateway**: Validates tool schemas, enforces fail-closed behavior, redacts secrets, and halts sensitive operations (`HUMAN_APPROVAL`) with SHA-256 `action_hash` binding so modified payloads invalidate prior approvals.
- **8-Step Agent Onboarding**: Persistent console wizard generating one-time HMAC-hashed `trace_sk_...` credentials, live framework SDK snippets, tool schema registration, policy assignment, capability configuration, and 6-point verification.
- **Live Monitoring, Threat Investigation & Audit**: Real-time SSE security telemetry, interactive agent action runner, incident provenance timelines, and SHA-256 hash-chained audit verification.
- **Red Team Lab & CI/CD Regression Gate**: Compares baseline vs TRACE-protected execution across 18 custom scenarios and AgentDojo-compatible suites (`Banking`, `Workspace`, `Slack`).

---

## Quick Start (Local)

### 1. Python Environment & Database
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install setuptools wheel fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy aiosqlite "psycopg[binary]" asyncpg greenlet alembic httpx pytest pytest-asyncio pyjwt bcrypt python-multipart websockets jsonschema email-validator ruff mypy mcp langchain-core langgraph
.\.venv\Scripts\pip.exe install --no-deps --no-build-isolation -e packages/trace-core -e packages/trace-sdk -e packages/trace-adapters -e packages/trace-mcp -e packages/trace-integrations

cd apps\api
..\..\.venv\Scripts\alembic.exe upgrade head
..\..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend Build (for single-port UI + API at `http://localhost:8000`)
```powershell
cd apps\console
npm install
npm run build
```
Open **`http://localhost:8000`** (local dev admin: `admin@trace.sec` / `TraceAdmin!2026`).  
*For Docker deployment, copy `.env.example` to `.env`, replace placeholder secrets, and run `docker compose up --build`.*

---

## Testing & Verification

```powershell
# Full Python test suite
.\.venv\Scripts\pytest.exe packages apps reference-agents attack-lab -v

# CI/CD Security Regression Gate (Custom + AgentDojo-Compatible Suites)
.\.venv\Scripts\python.exe attack-lab\runner\ci_gate.py

# Lint & Typecheck
.\.venv\Scripts\ruff.exe check packages apps/api/app attack-lab reference-agents
.\.venv\Scripts\mypy.exe packages/trace-core packages/trace-sdk packages/trace-adapters packages/trace-mcp
```

---

## Documentation

See [docs/README.md](./docs/README.md) for detailed architecture, API reference, SDK usage, adapter coverage & honest limitations, onboarding guide, security controls, and threat model.
