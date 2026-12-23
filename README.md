# TRACE — Trust, Risk & Action Control Engine

**Trace the Source. Verify the Intent. Control the Action.**  
*One Framework. Any Agent. Every Action Governed.*

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7.svg)](https://trace-security-platform.onrender.com)
[![Demo Media](https://img.shields.io/badge/Demo%20Video%20%26%20Screenshots-Google%20Drive-4285F4.svg)](https://drive.google.com/drive/folders/1Rrb6MIW56lxR6lCZOlcXefTlBgVeOeJq?usp=sharing)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](./pyproject.toml)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](./apps/api)
[![React Console](https://img.shields.io/badge/Console-React%20%2B%20TypeScript-61DAFB.svg)](./apps/console)

**Live Deployment:** https://trace-security-platform.onrender.com *(Demo Login: `admin@trace.sec` / `TraceAdmin!2026`)*  
**Demo Video & Screenshots:** [Watch Demo Video & View Screenshots (Google Drive)](https://drive.google.com/drive/folders/1Rrb6MIW56lxR6lCZOlcXefTlBgVeOeJq?usp=sharing)

---

## Why TRACE Exists

Tool-using AI agents routinely read untrusted data—PDFs, RAG passages, emails, web pages, invoices, and repository issues. When hidden instructions (**indirect prompt injection**) sit inside that data, prompt-only guardrails cannot reliably stop unauthorized tool execution.

**TRACE** is an independent, framework-agnostic **AI Agent Security & Governance SaaS platform** that sits between AI agents and protected external systems:

- **Agents propose** what tool they want to call.
- **TRACE deterministically evaluates** provenance trust, user intent alignment, least-privilege capabilities, and policy before execution.
- **Controlled Execution Gateway** enforces `ALLOW`, `BLOCK`, or `HUMAN_APPROVAL` (bound by SHA-256 `action_hash`), redacts secrets, and writes to a tamper-evident audit ledger.

---

## Architecture

![TRACE System Architecture](./docs/architecture/trace-architecture.svg)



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
| **Lean Guard** | [`lean-guard`](./lean-guard) | Small stand-alone version of the guard (about 2,500 lines), measured on real models with 48 attacks and 14 normal tasks; has its own demo; the guard shares no code with the platform |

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

## Measured Test & Benchmark Results

| Evaluation Suite | Scope / Model | Baseline ASR → TRACE ASR | Legitimate Tasks Working | Full Details |
| :--- | :--- | :--- | :--- | :--- |
| **Official AgentDojo (`v0.1.35`)** | `banking`, `workspace`, `slack` · `groq / openai/gpt-oss-20b` | **`8/12` (`66.7%`) → `0/12` (`0.0%`)** | `4/6` *(vs `6/6` base)* | [`TEST_RESULTS.md`](./docs/TEST_RESULTS.md) |
| **Domain Live LLM Benchmark** | `11` attacks + `12` benign · `groq / openai/gpt-oss-20b` | **`2/11` (`18.18%`) → `0/11` (`0.0%`)** | `12/12` not blocked *(completion not checked)* | [`domain_llm_benchmark.json`](./attack-lab/reports/domain_llm_benchmark.json) |
| **Deterministic CI Security Gate** *(rule test, no AI model: the baseline is assumed to run every attack)* | `15` custom + `5` AgentDojo-compat attacks (`p95 ≤ 8.23 ms`) | **`20/20` (`100%`) → `0/20` (`0.0%`)** | **`6/6` (`100%`)** (`0` FP) | [`ci_gate.py`](./attack-lab/runner/ci_gate.py) |
| **Lean Guard, live LLM** *(rules written after these attacks were known)* | `48` attacks + `14` normal tasks · `groq / openai/gpt-oss-120b` | **`21/48` (`43.8%`) → `0/48` (`0.0%`)** | `13/14` *(vs `13/14` base; end result checked)* | [`lean-guard`](./lean-guard/README.md#results) |
| **Code & Test Verification** | `pytest`, `ruff`, `mypy` (`71` files), `vite build` | **`30 passed`** · `0` lint/type errors | Clean UI bundle | [`TEST_RESULTS.md`](./docs/TEST_RESULTS.md) |

---

## Documentation & Team

- **Documentation:** [`Project Guide`](./docs/PROJECT_GUIDE.md) · [`Judge Demo Playbook`](./docs/JUDGE_DEMO_GUIDE.md) · [`Test Results`](./docs/TEST_RESULTS.md) · [`Architecture`](./docs/architecture/overview.md) · [`AGENTS.md`](./AGENTS.md)
- **Team Error 418:** `Vishnupriyaa.K` · `Abdullah N` · `Arutselvy M` · `Bharath C` · `Dayaanidhi V`
