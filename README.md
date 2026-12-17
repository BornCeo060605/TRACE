# TRACE — Trust, Risk & Action Control Engine

**Trace the Source. Verify the Intent. Control the Action.**  
*One Framework. Any Agent. Every Action Governed.*

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](./pyproject.toml)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](./apps/api)
[![React Console](https://img.shields.io/badge/Console-React%20%2B%20TypeScript-61DAFB.svg)](./apps/console)

---

## Why TRACE Exists

Tool-using AI agents routinely read untrusted data—PDFs, RAG passages, emails, web pages, invoices, and repository issues. When hidden instructions (**indirect prompt injection**) sit inside that data, prompt-only guardrails cannot reliably stop unauthorized tool execution.

**TRACE** is an independent, framework-agnostic **AI Agent Security & Governance SaaS platform** that sits between AI agents and protected external systems:

- **Agents propose** what tool they want to call.
- **TRACE deterministically evaluates** provenance trust, user intent alignment, least-privilege capabilities, and policy before execution.
- **Controlled Execution Gateway** enforces `ALLOW`, `BLOCK`, or `HUMAN_APPROVAL` (bound by SHA-256 `action_hash`), redacts secrets, and writes to a tamper-evident audit ledger.

---

## Architecture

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
        P1["2. Source Intelligence (Provenance & Taint Lineage)"]
        I1["3. Intent Intelligence (Immutable Task IntentAnchor)"]
        C1["4. Authority Intelligence (Server-Side Capabilities)"]
        R1["5. Risk & Deterministic Policy Engine"]
        RT{"6. Conditional Routing"}
    end

    subgraph Enforcement["Controlled Execution & Assurance"]
        AL["ALLOW → Execute Tool + Redaction + OutputValidator"]
        AP["HUMAN_APPROVAL → Halt Action (SHA-256 action_hash)"]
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

## Core Modules

| Component | Package / App | Responsibility |
| :--- | :--- | :--- |
| **TRACE Core** | [`packages/trace-core`](./packages/trace-core) | Framework-agnostic contracts, Provenance/Intent/Capability/Risk/Policy engines, LangGraph `StateGraph`, `OutputValidator`, and hash-chained audit logger |
| **Python SDK** | [`packages/trace-sdk`](./packages/trace-sdk) | `TraceClient`, `TraceContext`, `@protect_tool`, and `ProtectedTool` supporting embedded Core and remote SaaS modes |
| **Adapters & MCP** | [`packages/trace-adapters`](./packages/trace-adapters), [`packages/trace-mcp`](./packages/trace-mcp) | Integrations for LangGraph, CrewAI, AutoGen, OpenAI Agents, Google ADK, Custom Python, REST, and MCP proxy servers |
| **Integrations** | [`packages/trace-integrations`](./packages/trace-integrations) | Scoped connectors, sandboxed Insurance RAG, Finance & Cloud Ops simulators, and rotating Groq/OpenAI LLM tool-calling client |
| **SaaS Backend** | [`apps/api`](./apps/api) | FastAPI `/api/v1` platform, RBAC, 8-step agent onboarding, HMAC-hashed `trace_sk_...` credentials, approvals, SSE monitor, and Live Playground |
| **Security Console** | [`apps/console`](./apps/console) | React + TypeScript UI for Agent Registry, Onboarding, Approvals, Policy Management, Live Monitor, Threat Investigation, and Agent Playground |
| **Reference Agents** | [`reference-agents`](./reference-agents) | Real LLM-powered Insurance RAG, Financial Fraud, Engineering, and Cloud Ops demonstrations governed by one shared TRACE Core |
| **Red Team Lab** | [`attack-lab`](./attack-lab) | Adversarial prompt-injection & benign task suites, Baseline vs Protected comparison runner, and CI regression gate |

---

## Quick Start

```powershell
# 1. Configure environment (add your GROQ_API_KEY or OPENAI_API_KEY inside .env)
copy .env.example .env

# 2. Install Python dependencies & workspace packages
python -m venv .venv
.\.venv\Scripts\pip.exe install setuptools wheel fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy aiosqlite "psycopg[binary]" asyncpg greenlet alembic httpx pytest pytest-asyncio pyjwt bcrypt python-multipart websockets jsonschema email-validator ruff mypy mcp langchain-core langgraph
.\.venv\Scripts\pip.exe install --no-deps --no-build-isolation -e packages/trace-core -e packages/trace-sdk -e packages/trace-adapters -e packages/trace-mcp -e packages/trace-integrations

# 3. Build Console UI & start TRACE SaaS server
cd apps\console
npm install
npm run build

cd ..\api
..\..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Open **`http://localhost:8000`** (`admin@trace.sec` / `TraceAdmin!2026`), open **Agent Playground** or **Onboard Agent** to connect an agent on demand, run live tasks or custom prompt injections side by side, and inspect decisions in **Approval Center** and **Threat Investigation**.

*(For Docker Compose, configure `.env` and run `docker compose up --build`.)*

---

## Documentation & Team

- **Documentation Index:** [`docs/README.md`](./docs/README.md) · [`docs/architecture/overview.md`](./docs/architecture/overview.md) · [`AGENTS.md`](./AGENTS.md)
- **Team Error 418:** `Vishnupriyaa.K` · `Abdullah N` · `Arutselvy M` · `Bharath C` · `Dayaanidhi V`
- **License:** [MIT License](./LICENSE)
