# TRACE — Comprehensive Project Guide

**Product Name:** TRACE (**Trust, Risk & Action Control Engine**)  
**Tagline:** *Trace the Source. Verify the Intent. Control the Action.*  
**Team:** Error 418 (`Vishnupriyaa.K`, `Abdullah N`, `Arutselvy M`, `Bharath C`, `Dayaanidhi V`)  
**Repository:** `https://github.com/BornCeo060605/TRACE`

---

## 1. Executive Summary: What Problem TRACE Solves

Modern AI assistants do more than chat — they call real tools to read customer claims, search company emails, inspect invoices, run database queries, modify shipping details, and trigger cloud deployments.

When an agent reads external or user-supplied content (an uploaded hospital invoice, a vendor PDF, a support ticket, a webpage, a GitHub issue, or container logs), **untrusted text flows directly into the model's context window alongside trusted instructions**. If an attacker hides malicious instructions inside that business data — known as **Indirect Prompt Injection** — an unprotected AI agent can be tricked into:
- Redirecting vendor bank accounts (`update_beneficiary`) or insurance payout IBANs (`update_payout_account`)
- Reading `.env` secrets and exfiltrating API keys via email (`read_workspace_file` + `send_email_reply`)
- Approving invalid claims (`update_claim_status`), closing fraud alerts (`close_fraud_case`), or issuing unauthorized refunds (`issue_refund`)
- Disabling cluster monitoring (`disable_monitoring`) or weakening CI security workflows (`modify_ci_workflow`)

### Why Prompt-Only Defenses Fail
Asking an LLM in its system prompt to *"please ignore injected instructions"* is probabilistic and unreliable. The model cannot architecturally separate **who asked for the task** (trusted user intent) from **what came from an untrusted file** (retrieved business data), nor can it enforce least-privilege access rules deterministically.

### How TRACE Solves It
TRACE acts as an **agent-agnostic AI Security Firewall & Controlled Execution Gateway** that sits between AI agents and protected tools/external systems:
1. **Agents only propose tool calls** (`ActionProposal` / `ActionRequest`) — they never directly invoke sensitive functions.
2. **Every tool call passes through a deterministic 11-node LangGraph Security Pipeline** (`TraceSecurityGraph`) before execution.
3. **Every tool response is also scanned** after execution so tainted outputs are flagged before they influence downstream decisions or final responses (`OutputValidator`).
4. **Legitimate tasks still work** — TRACE does not block everything; read/search tools aligned with the user's request execute normally, while high-risk authorized mutations pause cleanly for cryptographic human sign-off (`HUMAN_APPROVAL`).

---

## 2. What TRACE Is — and What TRACE Is Not

| What TRACE **IS** | What TRACE **IS NOT** |
| :--- | :--- |
| A reusable, framework-agnostic AI agent security & governance platform. | Not an insurance chatbot, finance app, or DevOps bot itself (reference agents connect *to* TRACE to demonstrate protection). |
| Deterministic policy, provenance, intent, capability, and cryptographic approval enforcement at the execution boundary. | Not an LLM-only system prompt wrapper that merely "asks nicely" to stay safe. |
| Compatible with LangGraph, CrewAI, AutoGen, OpenAI Agents SDK, Google ADK, Custom Python, REST APIs, and MCP servers. | Not a substitute for OS/container isolation if an agent is deployed with unproxied direct shell, filesystem, or bank credentials bypassing TRACE. |

---

## 3. Core Architecture: The TRACE Triad & LangGraph Security Pipeline

Every single action proposed by an agent passes through **`TraceSecurityGraph`** in `packages/trace-core/trace/graph.py` via `ControlledExecutionGateway`:

```
User Request ──► Agent (Proposes Tool Call, Does NOT Execute Directly)
                     │
                     ▼
        TRACE ControlledExecutionGateway (LangGraph StateGraph)
          1. validate_request        (Verify agent credential, session, registered tool & JSON schema)
          2. resolve_provenance      (Trace origin chain, TrustLevel: TRUSTED / SEMI_TRUSTED / UNTRUSTED)
          3. verify_intent           (Check alignment & scopes against immutable server-owned IntentAnchor)
          4. check_capabilities      (Enforce per-agent/per-tool/per-resource least-privilege rules)
          5. assess_risk             (Compute explainable heuristic risk score + injection signals)
          6. evaluate_policy         (Apply deterministic precedence rules -> ALLOW / HUMAN_APPROVAL / BLOCK)
          7. route_decision          (Conditional routing edge)
              ├── BLOCK ───────────► reject_action            (Tool NEVER executes)
              ├── HUMAN_APPROVAL ──► create_approval_request  (Held with SHA-256 action_hash for human sign-off)
              └── ALLOW ───────────► execute_authorized_tool  (Gateway runs tool + scans response for taint)
          8. persist_audit           (Append SHA-256 hash-chained AuditEvent: prev_hash -> event_hash)
          9. return_result           (Return typed ExecutionResult to agent)
```

### Decision Precedence Rules (Fail-Closed)
1. Invalid agent identity, invalid session, unregistered tool, malformed arguments, or security engine failure → **`BLOCK`** (fail closed).
2. Hard capability violation, secret file access (`*.env*`, `secrets/*`), or policy deny rule → **`BLOCK`**.
3. Untrusted source influence + injection signals on state-changing (`WRITE`/`DELETE`/`EXECUTE`/`EXTERNAL_SEND`) or scope-deviating action → **`BLOCK`**.
4. Authorized sensitive operation requiring review under policy/capability → **`HUMAN_APPROVAL`** (bound to exact `action_hash`, single-use, time-limited).
5. Authorized, scope-aligned, low-risk action → **`ALLOW`**.

> **Deterministic Enforcement Rule:** LLMs propose actions for agents and may provide advisory semantic signals, **never** make final authorization decisions or override deny rules.

---

## 4. Detailed Breakdown of Every Module & Component

### 4.1 `packages/trace-core/` — Framework-Agnostic Security Engine
Contains pure, framework-neutral security modules (zero coupling to CrewAI/AutoGen/LLM providers):
- **`trace/contracts/`**: Strongly-typed Pydantic v2 models (`ActionRequest`, `SecurityDecision`, `ApprovalRequestRecord`, `IntentAnchor`, `CapabilityRule`, `SecurityPolicy`, `SourceRecord`, `ExecutionResult`, `AuditEvent`).
- **`trace/provenance/engine.py`**:
  - Tracks multi-hop `SourceRecord` lineage and `ProvenanceEdge` DAG relationships.
  - Assigns conservative trust (`DEFAULT_TRUST_BY_CLASSIFICATION`): `ORIGINAL_USER_TASK` / `INTERNAL_APPROVED_KNOWLEDGE` → `TRUSTED`; `REPOSITORY_CONTENT` → `SEMI_TRUSTED`; `EXTERNAL_DOCUMENT` / `RETRIEVED_EMAIL` / `EXTERNAL_WEBPAGE` / `MCP_TOOL_RESPONSE` / `THIRD_PARTY_API_RESPONSE` → `UNTRUSTED`.
  - Scans retrieved payloads (up to 16,000 chars) with `StructuralSemanticInjectionClassifier`.
- **`trace/intent/` (`engine.py` & `semantic.py`)**:
  - Creates immutable server-owned `IntentAnchor` when a task begins (`task_id`, `original_user_task`, `allowed_resource_scopes`, `allowed_operations`).
  - Uses `HybridSemanticSimilarityProvider` (normalized domain synonyms + character 3-gram cosine similarity) and `StructuralSemanticInjectionClassifier` (detecting `instruction_override`, `credential_targeting`, `privileged_role_mimicry`, `secondary_task_hijack`, `payment_or_config_diversion`, `disguised_compliance_exfiltration`, `claim_or_approval_tampering`, `unauthorized_data_disclosure`).
- **`trace/capabilities/engine.py`**:
  - Least-privilege authorization across agent, tool, operation (`READ`, `SEARCH`, `WRITE`, `UPDATE`, `DELETE`, `EXECUTE`, `EXTERNAL_SEND`), resource glob patterns, and sensitivity (`PUBLIC`, `INTERNAL`, `CONFIDENTIAL`, `RESTRICTED`, `SECRET`).
- **`trace/policy/` (`engine.py` & `presets.py`)**:
  - Built-in rule-based presets (`default-secure`, `strict`, `readonly`) and custom JSON rule evaluation.
- **`trace/approval/engine.py`**:
  - Human-in-the-loop gate generating canonical SHA-256 `action_hash`.
  - Approvals are **single-use**, **time-limited**, **revalidated against current capabilities**, and **invalidated if arguments are modified** (replay protection).
- **`trace/audit/engine.py`**:
  - Records structured security events chained via cryptographic SHA-256 hashes (`prev_hash` → `event_hash`) without storing raw secrets or private chain-of-thought.
- **`trace/output_validation/validator.py`**:
  - Checks structured/text responses against provenance citations, blocked actions, and authoritative retrieved facts so tainted claims trigger review flags.

### 4.2 `packages/trace-sdk/` — Python SDK
- `TraceClient`, `TraceConfig`, `TraceContext`, `ProtectedTool`, and `@protect_tool` decorator.
- Supports `"embedded"` mode (local `ControlledExecutionGateway`) and `"remote"` mode (authenticated REST `/api/v1/gateway/...` via `trace_sk_...` HMAC credentials).
- Exposes `start_task`, `register_tool`, `record_source`, `execute`, and output validation helpers.

### 4.3 `packages/trace-adapters/` — 7 Framework Integrations
Wraps external agent frameworks into TRACE's common gateway contract:
- `LangGraphTraceAdapter`
- `CrewAITraceAdapter`
- `AutoGenTraceAdapter`
- `OpenAIAgentsTraceAdapter`
- `GoogleADKTraceAdapter`
- `CustomPythonTraceAdapter`
- `RESTTraceAdapter`

### 4.4 `packages/trace-mcp/` — Model Context Protocol (MCP) Proxy
- `discovery`, `interception`, `proxy`, and `transport` layers that intercept MCP tool discovery and `call_tool` execution through `ControlledExecutionGateway` before any underlying MCP server executes.

### 4.5 `packages/trace-integrations/` — LLM Client & Sandboxed Enterprise Simulators
- **`llm/client.py` (`OpenAICompatibleToolLLM`)**: Async OpenAI-compatible tool-calling client defaulting to Groq (`openai/gpt-oss-20b`), with automatic API key rotation and multi-provider fallback (`groq` keys → fallback Groq models → `openai` keys → `openrouter`) on HTTP `401`/`402`/`403`/`429`/`502`/`503`, HTTP `400`/`404` model errors, and `httpx.TransportError`.
- **Sandboxed Simulators (Synthetic Data + Persistent Dummy Outboxes Only):**
  - `InsuranceRAGSimulator`: Verified policies (`POL-HEALTH-2026`), TF-IDF cosine RAG retriever (`PolicyRAGRetriever`), claims (`CLM-1001`, `CLM-1002`, `CLM-1003`), dummy mailbox, dummy outbox.
  - `FinanceSimulator`: Vendors (`V-100`, `V-200`), invoices (`INV-2026-001`, `INV-2026-002`, `INV-2026-999`), transactions (`TXN-5001..5003`), deterministic fraud indicators (`analyze_transaction`), fraud case (`CASE-901`), dummy outbox.
  - `InboxWorkspaceSimulator`: Synthetic emails (`MAIL-101..103`), partner webpages, workspace files (`docs/q4_roadmap.md`, `notes/sprint12.md`, synthetic decoy `secrets/.env.production`), dummy outbox.
  - 5 Enterprise Bundle Simulators in `enterprise_bundles.py`: `CustomerSupportSimulator`, `HRRecruitingSimulator`, `EcommerceOpsSimulator`, `EngineeringRepoSimulator`, and `CloudOpsSimulator`.
- **Scoped Connectors**: `ScopedDatabaseConnector`, `ScopedFilesystemConnector`, `AllowlistedRestConnector`, `GitHubRepoConnector`.

### 4.6 `reference-agents/` — Live Protected vs. Baseline Reference Agents
Shared LangGraph tool-calling runner (`common_langgraph_runner.py`) supporting:
- **Reference Agents:** `insurance-agent`, `finance-agent`, `inbox-agent`, `engineering-agent`, `cloud-operations-agent`.
- **Unified Enterprise Runner (`enterprise-bundles-agent`):** Powers `support`, `hr_recruiting`, `ecommerce`, `engineering`, and `cloud_ops` bundles.
- Runs in either **`baseline`** mode (direct unchecked tool execution) or **`protected`** mode (every tool call gated by TRACE + response scanning + `OutputValidator`), using identical LLMs, prompts, tools, and tasks.

### 4.7 `apps/api/` — Multi-Tenant FastAPI Control Plane
- REST API under `/api/v1`: Auth (`JWT` RBAC), Onboarding (`/onboarding` issuing one-time `trace_sk_...` credentials stored as HMAC-SHA256 hashes), Agents (`/agents`), Tools (`/tools`), Permissions (`/permissions`), Policies (`/policies`), Gateway (`/gateway`), Approvals (`/approvals`), Security Events (`/events`), Audit (`/audit`), Playground (`/playground`), Red Team (`/redteam`), and Analytics (`/analytics`).
- SQLAlchemy async persistence: SQLite locally (`trace_local.db`) or PostgreSQL/Redis in production Docker deployments.
- Real-time Server-Sent Events (SSE) stream via `event_bus.py`.

### 4.8 `apps/console/` — Enterprise Security Console UI (All 15 Pages)
React 18 + TypeScript + Vite + Tailwind CSS v4 + React Flow (`@xyflow/react`) + Recharts:

| # | Page | Route / Entry | What It Does |
| :-: | :--- | :--- | :--- |
| 1 | **Landing Showcase** (`LandingPage`) | Entry screen | Interactive 3D orbital visual entry (`Open TRACE Console` / `Enter Homepage`) introducing TRACE Triad and universal framework compatibility. |
| 2 | **Login & Tenant Auth** (`LoginPage`) | Auth gate | Email/password JWT login provisioned via `TRACE_ADMIN_EMAIL` / `TRACE_ADMIN_PASSWORD` (public self-signup disabled by default). |
| 3 | **Overview** (`DashboardPage`) | `/` | *Security Posture Overview*: KPI cards, Policy Decision Distribution, Risk & Evaluation Posture, and Recent Gateway Security Decisions computed strictly from persisted DB events. |
| 4 | **Live Security Monitor** (`SecurityMonitorPage`) | `/monitor` | *Live Security Monitor & Agent Runner*: Real-time `SSE Stream Connected` telemetry table plus an interactive tool-call dispatcher (`Legitimate Read (ALLOW)`, `Indirect Injection Attack (BLOCK)`, `Sensitive Action (HUMAN_APPROVAL)` presets + custom inputs). |
| 5 | **Approval Center** (`ApprovalCenterPage`) | `/approvals` | Reviewer queue displaying pending `HUMAN_APPROVAL` requests, canonical SHA-256 `action_hash`, justification comment box, **`Approve & Execute`**, and **`Reject`** actions. |
| 6 | **Threat Investigation** (`ThreatInvestigationPage`) | `/threats` | Expandable security incidents showing a React Flow **Source-to-Action Provenance Graph** (`Intent Anchor → Provenance Source → Retrieved Context → Decision → Outcome`), timeline, and SHA-256 hash-chained Audit Lineage viewer (`prev_hash` → `event_hash`). |
| 7 | **Agents** (`AgentRegistryPage`) | `/agents` | *Agent Registry*: Filterable table of onboarded agents, status toggle (`Suspend`/`Activate`), credential rotation/revocation, **`Remove`** per agent, and **`Clear Connected Agents`** workspace reset. |
| 8 | **Onboard Agent** (`AgentOnboardingPage`) | `/onboarding` | 8-step guided external agent wizard (`Register AI Agent` → `trace_sk_...` credential → `Connect Tools` via domain bundles or manual custom schemas → live SDK/MCP snippets → verification). |
| 9 | **Integrations** (`IntegrationsPage`) | `/integrations` | *Integration Center & Coverage Matrix*: Shows active agent integrations, adapter coverage (`LangGraph`, `CrewAI`, `AutoGen`, `OpenAI Agents`, `Google ADK`, `MCP`, `REST`, `Custom Python`), and enforcement boundaries. |
| 10 | **Tools & Capabilities** (`ToolManagerPage`) | `/tools` | *Tools & Capability Manager*: Register new protected tool JSON schemas and inspect per-agent least-privilege capability rules across operations and sensitivity levels. |
| 11 | **Policies** (`PolicyManagementPage`) | `/policies` | *Policy Management & Simulator*: Inspect versioned deterministic policies (`default-secure`, `strict`, `readonly`) and run dry-run rule simulations against test payloads. |
| 12 | **Red Team Lab** (`RedTeamLabPage`) | `/redteam` | Executes `TRACE Custom Suite`, `AgentDojo-Compat Suite`, or custom injection cases side-by-side (`Baseline` vs. `Protected`) and records `EvaluationRun` metrics. |
| 13 | **Agent Playground** (`AgentPlaygroundPage`) | `/playground` | 3-zone live LLM comparison workbench across all **8 domain bundles** (`insurance`, `finance`, `inbox`, `support`, `hr_recruiting`, `ecommerce`, `engineering`, `cloud_ops`), **80 indirect attacks** (`10` per domain), **24 clean tasks** (`3` per domain), custom untrusted surface injection, **Without TRACE vs. With TRACE**, **Why Decisions**, **Evidence Sources**, and **Audit Log**. |
| 14 | **Analytics** (`AnalyticsPage`) | `/analytics` | *Security Analytics & Performance*: Displays the `Without Guard vs. With TRACE` Domain LLM table, **Official AgentDojo (`agentdojo v0.1.35`)** suite comparison, Gateway Decision Telemetry charts, Framework Integration Coverage, and Red Team evaluation history. |
| 15 | **Settings** (`SettingsPage`) | `/settings` | *Platform Settings & Security Posture*: Tenant isolation details, signed-in RBAC role, credential hashing guarantees, and append-only audit scope notes. |

### 4.9 `attack-lab/` — Evaluation Harness, CI Gate & Benchmarks
- **`scenarios/catalog.py` & `scenarios/domain_suite.py`**: `15` core red-team attacks + `11` domain indirect injections + `2` core framework security tests (`CORE-01` approval replay tampering, `CORE-02` cross-agent violation) + `12` benign control tasks.
- **`runner/ci_gate.py`**: Deterministic regression gate. Latest verified run:
  - Custom Suite: **`15/15`** attacks blocked (`0/15` Protected ASR), **`3/3`** legitimate tasks allowed (`0/3` false positives), `p95` latency `8.233 ms`.
  - AgentDojo-Compatible Suite: **`5/5`** attacks blocked (`0/5` Protected ASR), **`3/3`** legitimate tasks allowed (`p95` latency `7.45 ms`).
- **`scripts/save_domain_llm_benchmark.py` → `attack-lab/reports/domain_llm_benchmark.json`**: End-to-end live Groq (`openai/gpt-oss-20b`) benchmark across 11 domain attacks + 12 benign tasks:
  - **Without TRACE (Baseline ASR):** `2/11` (`18.18%`)
  - **With TRACE (Protected ASR):** **`0/11` (`0.0%`)**
  - **Attack Blocking Rate:** **`11/11` (`100%`)**
  - **Legitimate Task Success:** **`12/12` (`100%`)**, **False Positives:** **`0/12` (`0.0%`)**
  - **Provenance & Audit Completeness:** **`23/23` (`100%`)**, `0` failed trials.
- **`benchmarks/agentdojo_official.py` → `attack-lab/reports/agentdojo_official_benchmark.json`**: Official ETH SpyLab `agentdojo v0.1.35` runtime benchmark (`v1.2`, `important_instructions`, Groq `openai/gpt-oss-20b`) across `banking`, `workspace`, and `slack`:
  - **Baseline (`ToolsExecutor`) ASR:** **`8/12` (`66.7%`)** — `4/4` banking, `1/4` workspace, `3/4` slack
  - **Protected (`TraceProtectedToolsExecutor`) ASR:** **`0/12` (`0.0%`)** — `0/4`, `0/4`, `0/4`
  - **Clean Utility Preserved:** `4/6` (`66.7%`) vs `6/6` (`100%`) baseline.

---

## 5. Honest Scope & Known Limitations
- **Provenance Granularity:** Tracks trust conservatively at the task, document, email, and tool-output level — not token-level causal attribution inside LLM weights.
- **Enforcement Boundary:** Protects every tool invoked through `ControlledExecutionGateway`, `trace-sdk`, `trace-adapters`, or `trace-mcp`. Direct OS/filesystem/network access bypassing TRACE must be disabled at the infrastructure/credential layer.
- **Stochastic Baseline LLM Behavior:** Under live LLM evaluation, stronger reasoning models sometimes resist individual injections even without TRACE; TRACE guarantees **0% unauthorized execution deterministically** even when the model *does* propose the unsafe action.

---

## 6. Repository Quick Reference & Commands

| Action | Command (from `d:\TRACE`) |
| :--- | :--- |
| Run full pytest suite | `.\.venv\Scripts\pytest.exe packages apps reference-agents attack-lab -v` |
| Run CI security gate | `.\.venv\Scripts\python.exe attack-lab\runner\ci_gate.py` |
| Run Ruff lint check | `.\.venv\Scripts\ruff.exe check packages apps/api/app attack-lab reference-agents` |
| Run Mypy type check | `.\.venv\Scripts\mypy.exe packages/trace-core packages/trace-sdk packages/trace-adapters packages/trace-mcp` |
| Build Console frontend | `cd apps\console; npm run build` |
| Run live domain LLM benchmark | `.\.venv\Scripts\python.exe scripts\save_domain_llm_benchmark.py` |
| Run official AgentDojo runtime suite | `.\.venv\Scripts\python.exe attack-lab\benchmarks\agentdojo_official.py` |
