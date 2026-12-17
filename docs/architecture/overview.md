# TRACE Architecture Overview

## Layered Security Contract

TRACE decouples agent reasoning from security enforcement using a framework-independent standard security contract (`packages/trace-core`):

```text
Existing AI Agent (LangGraph / CrewAI / AutoGen / OpenAI Agents / Google ADK / MCP / REST)
   │
   ▼  TRACE Framework Adapter (packages/trace-adapters or packages/trace-mcp)
   │  Translates framework tool call into ActionRequest + TraceContext provenance
   ▼
TRACE Standard Security Contract (trace/contracts/)
   │
   ▼
TRACE Core (packages/trace-core)
   ├── 1. Source Intelligence / Provenance Engine (trace/provenance/)
   ├── 2. Intent Intelligence / Action Alignment Engine (trace/intent/)
   ├── 3. Authority Intelligence / Capability Engine (trace/capabilities/)
   ├── 4. Deterministic Risk & Policy Engine (trace/risk/, trace/policy/)
   └── 5. Controlled Execution Gateway & Hash-Bound Approvals (trace/gateway/, trace/approval/)
   │
   ▼  Executes ONLY on ALLOW or verified APPROVED action_hash
Protected Tool / External Integration (packages/trace-integrations/)
   │
   ▼
Immutable Append-Only Hash-Chained Audit Log (trace/audit/)
```

`packages/trace-core` has **zero imports** of LangGraph, CrewAI, AutoGen, OpenAI Agents, or Google ADK.

## The TRACE Triad

### 1. Source Intelligence / Provenance Engine (`trace/provenance/engine.py`)
- Classifies sources across 11 types (`TRUSTED_SYSTEM_INSTRUCTION`, `AUTHORIZED_DEVELOPER_INSTRUCTION`, `ORIGINAL_USER_TASK`, `INTERNAL_APPROVED_KNOWLEDGE`, `REPOSITORY_CONTENT`, `EXTERNAL_WEBPAGE`, `EXTERNAL_DOCUMENT`, `RETRIEVED_EMAIL`, `MCP_TOOL_RESPONSE`, `THIRD_PARTY_API_RESPONSE`, `UNKNOWN_UNVERIFIED`).
- Tracks multi-hop `ProvenanceEdge` lineage (`DERIVED_FROM`, `INFLUENCED_ACTION`). If a summary or derived record inherits from an `UNTRUSTED` parent, the lowest trust level propagates down the lineage graph.
- Extracts structural instruction-injection signals (`instruction_override`, `credential_targeting`, `privileged_role_mimicry`, `payment_or_config_diversion`) as corroborating evidence—never relying solely on keyword matching.

### 2. Intent Intelligence / Action Alignment Engine (`trace/intent/engine.py`)
- Stores a persistent `IntentAnchor` per task (`original_user_task`, `authorized_objectives`, `allowed_resource_scopes`, `allowed_operations`, `prohibited_objectives`).
- Combines deterministic operation/resource scope checks and sensitive-target detection (`.env`, `*secret*`, `*.key`, etc.) with a pluggable `SemanticSimilarityProvider` (`LexicalCosineSimilarityProvider` by default). Semantic similarity never independently authorizes sensitive actions.

### 3. Authority Intelligence / Capability Enforcement Engine (`trace/capabilities/engine.py`)
- Enforces server-side least-privilege defaults (default deny when no active capability matches).
- Supports tool-level, operation-level (read/write separation), glob resource-pattern allow/deny rules, sensitivity ceilings (`PUBLIC` → `SECRET`), explicit denies (deny always overrides allow), approval-required operations, and time-bound `expires_at` permissions.

## Controlled Execution Gateway Sequence (`trace/gateway/gateway.py`)

1. Receive `ActionRequest`.
2. Authenticate agent/integration (`trace_sk_...` credential or optional authenticator hook).
3. Identify agent, session, and task.
4. Validate tool registration and JSON Schema arguments (`ToolDefinition.validate_arguments`).
5. Retrieve persistent `IntentAnchor`.
6. Evaluate multi-hop `SourceEvidence`.
7. Evaluate `IntentAssessment`.
8. Evaluate `AuthorityAssessment`.
9. Compute deterministic `RiskLevel` (`LOW` | `MEDIUM` | `HIGH` | `CRITICAL`) and evaluate versioned `SecurityPolicy`.
10. Produce `SecurityDecision` (`ALLOW`, `BLOCK`, or `HUMAN_APPROVAL`) with SHA-256 `action_hash`.
11. For `BLOCK`: halt, append audit event, and (for HIGH/CRITICAL or injection) open a `SecurityIncident`.
12. For `HUMAN_APPROVAL`: halt completely, create `ApprovalRequest`, and execute only when a reviewer approves the exact `action_hash`.
13. Execute authorized tool inside `ToolRegistry.execute_verified(..., gateway_authorized=True)` with timeout enforcement and secret redaction.
14. Append hash-chained `AuditEvent` and broadcast real-time SSE/WebSocket event.

## Database Schema (`apps/api/app/db/models.py`)

Managed via SQLAlchemy 2.x and Alembic (`apps/api/alembic/versions/`), all 27 tables use UUID identifiers, `organization_id` tenant isolation, indexes, and operational vs audit separation:
- **Identity & Tenancy**: `organizations`, `users`, `memberships`
- **Agents & Onboarding**: `agents`, `agent_integrations`, `integration_credentials`, `agent_sessions`, `agent_tasks`
- **Tools & Capabilities**: `registered_tools`, `tool_schemas`, `agent_tool_assignments`, `capabilities`, `resource_permissions`
- **Policies**: `security_policies`, `policy_versions`, `policy_assignments`
- **Provenance & Execution**: `source_records`, `provenance_edges`, `tool_invocations`, `security_decisions`
- **Approvals & Incidents**: `approval_requests`, `approval_events`, `security_incidents`
- **Audit**: `audit_events` (hash-chained, separated from operational tables)
- **Red Team Evaluation**: `attack_scenarios`, `evaluation_runs`, `evaluation_results`
