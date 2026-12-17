# Security Controls & Audit Integrity

## Platform Security Controls
- **Authentication & RBAC**: JWT bearer authentication for console users with role checks (`admin`, `security_analyst`, `developer`, `approver`, `viewer`).
- **Multi-Tenant Isolation**: Every organization-scoped query filters by `organization_id` derived from the verified JWT or agent credential.
- **Credential Storage & Revocation**: Agent keys (`trace_sk_...`) are shown once at creation, hashed with HMAC-SHA256 (`TRACE_CREDENTIAL_HMAC_PEPPER`), and can be rotated or revoked immediately (`revoked_at`).
- **Secret Redaction**: `trace/execution/redaction.py` redacts sensitive keys (`api_key`, `token`, `password`, `authorization`, etc.) and token patterns (`trace_sk_`, `sk-`, `gsk_`, `ghp_`, `Bearer ...`, private key headers) from logs, tool outputs, and audit payloads.
- **Fail-Closed Gateway**: If security evaluation fails unexpectedly on a protected tool, TRACE raises `GatewayUnavailableError` and refuses execution.
- **Hash-Bound Approvals**: Every `HUMAN_APPROVAL` binds a SHA-256 `action_hash` over `(agent_id, task_id, tool_name, operation, target_resource, arguments, policy_version)`. Any modification to arguments, target, or policy version invalidates the approval.
- **Rate Limiting & Security Headers**: Sliding-window rate limiting middleware and `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control` headers on all responses.

## Audit Storage Architecture
- `audit_events` is separated from operational tables (`tool_invocations`, `approval_requests`, `agents`) and stores sequential SHA-256 hash links (`prev_hash` → `event_hash`).
- `GET /api/v1/audit/verify` recomputes every event hash in chronological order to detect tampering.
- **Honest Storage Boundary**: Application-level append-only tables and hash chaining protect against accidental mutation and detect post-hoc row edits, whereas a compromised database superuser could rewrite the entire chain. Production deployments requiring external tamper-evidence should anchor periodic `event_hash` checkpoints to WORM object storage or an external append-only ledger.
