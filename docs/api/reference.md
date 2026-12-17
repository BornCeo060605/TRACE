# TRACE REST, SSE & WebSocket API Reference (`/api/v1`)

Interactive OpenAPI documentation is automatically served by FastAPI at `/docs` and `/openapi.json`.

## Authentication
- **Console / User JWT**: `POST /api/v1/auth/login` or `POST /api/v1/auth/register` returns a `Bearer` JWT scoped to `(user_id, organization_id, role)`.
- **Agent Gateway Credential**: Agents authenticate using one-time `trace_sk_...` credentials (`Authorization: Bearer trace_sk_...`, `X-TRACE-Agent-ID: <agent_id>`). Credentials are stored solely as HMAC-SHA256 hashes and can be rotated or revoked immediately.

## Endpoint Groups

| Domain | Endpoints | Purpose |
| :--- | :--- | :--- |
| Auth | `POST /auth/login`, `POST /auth/register`, `GET /auth/me` | JWT issuance & org identity |
| Agents | `POST /agents`, `GET /agents`, `GET /agents/{id}`, `PATCH /agents/{id}`, `POST /agents/{id}/credentials`, `POST /agents/{id}/credentials/{cred_id}/revoke` | Agent registry & credential lifecycle |
| Onboarding | `POST /onboarding/register`, `PATCH /onboarding/{id}/step`, `GET /onboarding/{id}/snippets`, `POST /onboarding/{id}/verify`, `POST /onboarding/{id}/activate`, `GET /onboarding/{id}/status` | Persistent 8-step onboarding wizard |
| Integrations | `GET /integrations`, `POST /integrations`, `POST /integrations/{id}/test`, `GET /integrations/coverages` | Integration records & adapter coverage reports |
| Tools | `POST /tools`, `GET /tools`, `POST /agents/{id}/tools/{tool_id}/assign` | Tool registration & JSON schema storage |
| Permissions | `GET /agents/{id}/permissions`, `PUT /agents/{id}/permissions`, `DELETE /permissions/capabilities/{cap_id}` | Least-privilege capability & resource rules |
| Policies | `GET /policies`, `POST /policies`, `POST /policies/{id}/versions`, `POST /agents/{id}/policies`, `POST /policies/test` | Versioned policy CRUD, assignment & dry-run simulator |
| Gateway | `POST /gateway/tasks`, `POST /gateway/sources`, `POST /authorize`, `POST /gateway/execute` | Intent anchor, provenance registration & controlled execution |
| Approvals | `GET /approvals`, `POST /approvals/{id}/approve`, `POST /approvals/{id}/reject` | Human approval queue; approval executes exact hash-bound action |
| Live Monitor & Incidents | `GET /security-events`, `GET /security-events/stream` (SSE), `WS /security-events/ws`, `GET /incidents`, `GET /incidents/{id}` | Real-time security telemetry & incident provenance timeline |
| Audit | `GET /audit`, `GET /audit/verify` | Append-only audit log & SHA-256 chain verification |
| Red Team | `GET /redteam/scenarios`, `POST /redteam/runs`, `GET /redteam/runs`, `GET /redteam/runs/{id}` | Adversarial baseline vs protected evaluation |
| Analytics | `GET /analytics/overview`, `GET /analytics/frameworks` | Real SQL-aggregated KPIs & framework coverage |
