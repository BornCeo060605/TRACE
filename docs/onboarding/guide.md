# 8-Step Agent Onboarding Guide

TRACE Console (`/onboarding`) provides a persistent, database-backed 8-step wizard:

1. **Register Agent (`POST /onboarding/register`)**: Collects name, owner, environment (`development | staging | production`), description, and framework; issues a unique agent UUID and a one-time `trace_sk_...` credential (stored as HMAC-SHA256 hash).
2. **Select Integration Method (`PATCH /onboarding/{id}/step`, `GET /onboarding/{id}/snippets`)**: Generates runnable install commands, environment setup, and actual SDK/adapter code tailored to the selected framework and integration method.
3. **Connect Tools (`POST /tools`)**: Registers protected tools with categories, resource scopes, allowed operations, sensitivity levels, human-approval flags, and JSON input schemas.
4. **Assign Security Policy (`POST /agents/{id}/policies`)**: Assigns `default-secure`, `strict-governance`, `read-only`, or a custom versioned organizational policy.
5. **Configure Permissions (`PUT /agents/{id}/permissions`)**: Configures least-privilege tool capabilities, read/write separation, allowed/denied resource globs, and approval-required operations.
6. **Verify Integration (`POST /onboarding/{id}/verify`)**: Validates active credentials, adapter configuration, tool schemas, policy assignment, capability rules, and gateway readiness—computing real security coverage percentage and listing any remaining gaps.
7. **Activate Monitoring (`POST /onboarding/{id}/activate`)**: Refuses activation (`400 Bad Request`) if any verification check fails; activates monitoring once all checks pass.
8. **Launch Red Team Lab (`POST /redteam/runs`)**: Runs baseline vs TRACE-protected adversarial scenarios against the newly onboarded agent and displays action-level outcomes without falsely certifying security.
