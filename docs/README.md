# TRACE Documentation

**TRACE — Trust, Risk & Action Control Engine**
*Trace the Source. Verify the Intent. Control the Action.*

This `docs/` directory documents every component actually built and verified in the TRACE monorepo.

## Documentation Index

| Section | Document | Contents |
| :--- | :--- | :--- |
| Architecture | [architecture/overview.md](./architecture/overview.md) | Layered design, TRACE Triad, 14-step Gateway flow, 27-table DB schema |
| API Reference | [api/reference.md](./api/reference.md) | Versioned `/api/v1` REST, SSE, WebSocket endpoints & RBAC |
| Python SDK | [sdk/python-sdk.md](./sdk/python-sdk.md) | `TraceConfig`, `TraceClient`, `TraceContext`, `@protect_tool` |
| Adapters & MCP | [adapters/compatibility-and-coverage.md](./adapters/compatibility-and-coverage.md) | Framework adapters, MCP Proxy, and honest enforcement boundaries |
| Onboarding | [onboarding/guide.md](./onboarding/guide.md) | 8-step Agent Onboarding wizard & verification workflow |
| Security & Audit | [security/controls-and-audit.md](./security/controls-and-audit.md) | Credential hashing, fail-closed execution, hash-bound approvals, audit chain |
| Threat Model | [threat-model/threat-model.md](./threat-model/threat-model.md) | Threat boundaries, Red Team Lab scenarios & evaluation formulas |
| Deployment & Testing | [deployment/setup-and-testing.md](./deployment/setup-and-testing.md) | Exact local, Docker, migration, and test commands |
