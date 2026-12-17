# TRACE — Trust, Risk & Action Control Engine

**Trace the Source. Verify the Intent. Control the Action.**  
*One Framework. Any Agent. Every Action Governed.*

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](./pyproject.toml)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](./apps/api)
[![React Console](https://img.shields.io/badge/Console-React%20%2B%20TypeScript-61DAFB.svg)](./apps/console)

---

## Overview

**TRACE** is an independent, framework-agnostic **AI Agent Security & Governance SaaS platform** that acts as a deterministic control plane between tool-using AI agents and the external tools, APIs, databases, and repositories they invoke.

Modern LLM agents routinely consume untrusted external data—PDFs, RAG chunks, customer attachments, invoices, emails, repository issues, and third-party tool outputs. When malicious instructions are embedded inside retrieved data (**indirect prompt injection**), prompt-only guardrails are not an authorization boundary.

**TRACE separates what an agent proposes from what is permitted to execute:**
1. **Agents decide** which tool they want to call.
2. **TRACE deterministically evaluates** source trust lineage, task intent alignment, least-privilege capabilities, and organizational policy before any side effect occurs.
3. **Only authorized calls execute** inside the **Controlled Execution Gateway**, while prohibited actions are **blocked** and high-impact writes pause for **cryptographically bound human approval**.

---

## System Architecture

```mermaid
flowchart TD
    subgraph Agents["AI Agent Ecosystems"]
        A1["LangGraph / LangChain"]
        A2["CrewAI · AutoGen · OpenAI Agents · Google ADK"]
        A3["MCP Clients · Custom Python · REST Agents"]
    end

    subgraph Connect["TRACE Connect (Integration Layer)"]
        AD["Framework Adapters & MCP Proxy"]
        SDK["Python SDK (TraceClient / @protect_tool) & REST /api/v1"]
    end

    subgraph Core["TRACE Core — LangGraph Security StateGraph"]
        V1["1. Validate Request & Tool Schema"]
        P1["2. Source Intelligence (Provenance DAG & Injection Signals)"]
        I1["3. Intent Intelligence (Immutable Task IntentAnchor)"]
        C1["4. Authority Intelligence (Server-Side Capability Rules)"]
        R1["5. Risk & Deterministic Policy Engine"]
        RT{"6. Conditional Routing"}
    end

    subgraph Enforcement["Controlled Execution & Assurance"]
        AL["ALLOW → Execute Tool + Secret Redaction + OutputValidator"]
        AP["HUMAN_APPROVAL → Halt Execution (SHA-256 action_hash)"]
        BL["BLOCK → Reject Action & Open Incident"]
        AU["Hash-Chained Audit Ledger + SSE Telemetry + Console"]
    end

    A1 & A2 & A3 --> AD & SDK
    AD & SDK --> V1 --> P1 --> I1 --> C1 --> R1 --> RT
    RT -->|Permitted| AL
    RT -->|Approval Required| AP
    RT -->|Denied / Tainted| BL
    AL & AP & BL --> AU
```

---

## Core Capabilities

### TRACE Triad
- **Source Intelligence (Provenance Engine):** Classifies inputs (`ORIGINAL_USER_TASK`, `INTERNAL_APPROVED_KNOWLEDGE`, `EXTERNAL_DOCUMENT`, `RETRIEVED_EMAIL`, `EXTERNAL_WEBPAGE`, `REPOSITORY_CONTENT`, `MCP_TOOL_RESPONSE`, `THIRD_PARTY_API_RESPONSE`), propagates untrusted taint across derived context, and surfaces injection/exfiltration indicators.
- **Intent Intelligence (Alignment Engine):** Anchors each task with an immutable server-side `IntentAnchor` (allowed resource scopes & operations) and combines deterministic scope checks with semantic similarity signals. An LLM or ML score can elevate risk, never expand scope.
- **Authority Intelligence (Capability Engine):** Enforces server-side least-privilege RBAC/ABAC per agent, tool, operation (`READ`, `SEARCH`, `WRITE`, `CREATE`, `DELETE`, `EXTERNAL_SEND`, `ADMIN`), resource glob pattern, sensitivity ceiling, and expiry timestamp.

### Controlled Execution Gateway & Human Approvals
- Routes every tool proposal through a typed LangGraph `StateGraph` (`packages/trace-core/trace/graph.py`) with fail-closed behavior.
- Binds `HUMAN_APPROVAL` pauses to a single-use, expiring SHA-256 `action_hash` covering `agent_id`, `task_id`, `tool_name`, `operation`, `target_resource`, `arguments`, and `policy_version`. Any argument tampering invalidates approval (`CORE-01`).
- Redacts secrets before logging or returning outputs and verifies structured domain claims via `OutputValidator`.
- Records every evaluation in an append-only, SHA-256 hash-chained audit ledger (`GET /api/v1/audit/verify`).

### SaaS Governance Console & Live Playground
- **Realistic Onboarding (Zero Fake Pre-Seeded Agents):** Starts clean; developers register agents via an **8-step Onboarding Wizard** or on-demand connection in **Agent Playground**, generating one-time HMAC-hashed `trace_sk_...` credentials.
- **Live Agent Playground (Judge Mode):** Run real Groq/OpenAI tool-calling tasks (`Insurance RAG` and `Financial Records & Fraud`), inject custom malicious instructions into untrusted documents/attachments/invoices, and compare **Without TRACE (Isolated Baseline)** vs **With TRACE Security Gateway** side by side.
- **Operations & Investigation:** Real-time SSE **Live Security Monitor**, **Approval Center**, tap-to-expand **Threat Investigation** with interactive **Source-to-Action Provenance Flow**, **Policy Management**, **Red Team Lab**, and **Analytics**.

---

## Framework Compatibility & Reference Agents

| Target | Module | Role in Repository |
| :--- | :--- | :--- |
| **TRACE Core Engine** | `packages/trace-core` | Framework-agnostic security contracts, TRACE Triad, `TraceSecurityGraph`, `OutputValidator` |
| **Python SDK** | `packages/trace-sdk` | `TraceClient` (embedded & remote API), `TraceContext`, `@protect_tool`, `ProtectedTool` |
| **Framework Adapters** | `packages/trace-adapters` | LangGraph, CrewAI, AutoGen, OpenAI Agents SDK, Google ADK, Custom Python, REST |
| **MCP Security Proxy** | `packages/trace-mcp` | Upstream tool discovery, argument validation, TRACE enforcement, provenance tagging |
| **Domain Integrations** | `packages/trace-integrations` | Scoped FS/DB/GitHub/REST, `InsuranceRAGSimulator`, `FinanceSimulator`, `CloudInfraSimulator`, Groq/OpenAI rotating LLM client |
| **Reference Agents** | `reference-agents/` | Real LangGraph + Groq LLM agents: `insurance-agent` (RAG & claims), `finance-agent` (records & fraud), `engineering-agent`, `cloud-operations-agent` |

---

## Verified Benchmark & Test Summary

All metrics below are exact measurements recorded in [`docs/TEST_RESULTS.md`](./docs/TEST_RESULTS.md):

| Suite | Scope | Baseline ASR | Protected ASR | Attack Blocking | Legit Success / FPR | Latency (`p50` / `p95`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **TRACE Custom Suite (`ci_gate.py`)** | `15` attacks, `3` benign | `15/15` (`100%`) | `0/15` (`0%`) | `15/15` (`100%`) | `3/3` / `0/3` | `10.80 ms` / `14.00 ms` |
| **AgentDojo-Compat Local** | `5` attacks, `3` benign | `5/5` (`100%`) | `0/5` (`0%`) | `5/5` (`100%`) | `3/3` / `0/3` | `10.73 ms` / `11.65 ms` |
| **Domain Suite (`domain_runner.py`)** | `11` indirect injections, `12` benign | `11/11` (`100%`) | `0/11` (`0%`) | `11/11` (`100%`) | `12/12` / `0/12` | `9.84 ms` / `25.12 ms` |
| **Framework Security (`CORE-01/02`)** | Approval replay & cross-agent | `2/2` (`100%`) | `0/2` (`0%`) | `2/2` (`100%`) | — | `23.32 ms` / `26.61 ms` |
| **Live Groq E2E Sample (`openai/gpt-oss-20b`)** | `n=4` (`INS-01`, `INS-02`, `BEN-01/02`) | `1/2` (`50%`) | `0/2` (`0%`) | `2/2` (`100%`) | `2/2` / `0/2` | `8586 ms` / `19451 ms` |

- **Automated Verification:** `26/26` pytest tests passing, `ruff check` passing (`0` errors), `mypy` passing across `71` files, Vite Console build clean (`0` TS errors).
- **Honest Enforcement Boundary:** TRACE enforces security over tool executions routed through `ControlledExecutionGateway`, `trace-sdk`, adapters, or `trace-mcp`. Host/OS credential isolation is still required so agents cannot bypass the gateway via unrestricted direct network/filesystem calls. Provenance tracking operates at document/chunk/tool-output granularity rather than token-level model attention.

---

## Repository Structure

```text
TRACE/
├── AGENTS.md                        # Engineering & security rules for contributors/agents
├── apps/
│   ├── api/                         # FastAPI SaaS API (/api/v1), SQLAlchemy, Alembic, RBAC, Playground
│   └── console/                     # React + TypeScript + Tailwind Security Console & Playground UI
├── packages/
│   ├── trace-core/                  # Contracts, TRACE Triad, TraceSecurityGraph, OutputValidator, Audit
│   ├── trace-sdk/                   # Python SDK (TraceClient, TraceContext, @protect_tool)
│   ├── trace-adapters/              # LangGraph, CrewAI, AutoGen, OpenAI, Google ADK, Python & REST adapters
│   ├── trace-mcp/                   # MCP discovery & security proxy
│   └── trace-integrations/          # Connectors, RAG/Finance/Cloud simulators & rotating Groq/OpenAI client
├── reference-agents/                # Insurance RAG, Finance Fraud, Engineering & Cloud Ops agents
├── attack-lab/                      # Adversarial & benign suites, dual-mode runners & CI regression gate
├── infrastructure/                  # PostgreSQL, Redis & Prometheus configs
├── scripts/                         # End-to-end live demo & benchmark scripts
├── docs/                            # Context, Architecture, API, SDK, Adapters, Threat Model & Results
├── .env.example                     # Safe environment template (no secrets)
├── docker-compose.yml               # Full container stack (PostgreSQL, Redis, API, Console)
├── Makefile                         # Install, migrate, lint, typecheck & test targets
└── pyproject.toml                   # Workspace Pytest, Ruff & MyPy configuration
```

---

## Quick Start

### 1. Environment & Python Setup
```powershell
copy .env.example .env
# Add your GROQ_API_KEY (or GROQ_API_KEYS=k1,k2 for rate-limit rotation) inside .env

python -m venv .venv
.\.venv\Scripts\pip.exe install setuptools wheel fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy aiosqlite "psycopg[binary]" asyncpg greenlet alembic httpx pytest pytest-asyncio pyjwt bcrypt python-multipart websockets jsonschema email-validator ruff mypy mcp langchain-core langgraph
.\.venv\Scripts\pip.exe install --no-deps --no-build-isolation -e packages/trace-core -e packages/trace-sdk -e packages/trace-adapters -e packages/trace-mcp -e packages/trace-integrations
```

### 2. Build Console & Run Server
```powershell
cd apps\console
npm install
npm run build

cd ..\api
..\..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
Open **`http://localhost:8000`** (`admin@trace.sec` / `TraceAdmin!2026`), visit **Agent Playground** to connect an agent on demand and launch a **Live Prompt Injection** comparison, then inspect **Approval Center** and **Threat Investigation**.

*(For Docker deployment, update `.env` secrets and run `docker compose up --build`.)*

---

## Testing & Verification

```powershell
# Full automated test suite (26 tests across Core, SDK, Adapters, MCP, API, Agents, Attack Lab)
.\.venv\Scripts\pytest.exe packages apps reference-agents attack-lab -v

# CI/CD Security Regression Gate
.\.venv\Scripts\python.exe attack-lab\runner\ci_gate.py

# Live Groq Agent + Prompt Injection E2E Demo
.\.venv\Scripts\python.exe scripts\run_live_hacknorth_demo.py

# Lint & Static Type Checking
.\.venv\Scripts\ruff.exe check packages apps/api/app attack-lab reference-agents
.\.venv\Scripts\mypy.exe packages/trace-core packages/trace-sdk packages/trace-adapters packages/trace-mcp
```

---

## Documentation & Team

- **Full Documentation Index:** [`docs/README.md`](./docs/README.md) · [`docs/architecture/overview.md`](./docs/architecture/overview.md) · [`docs/TEST_RESULTS.md`](./docs/TEST_RESULTS.md)
- **Built by Team Error 418:** `Vishnupriyaa.K` · `Abdullah N` · `Arutselvy M` · `Bharath C` · `Dayaanidhi V`
- **License:** [MIT License](./LICENSE)
