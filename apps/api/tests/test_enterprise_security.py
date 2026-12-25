"""Enterprise security tests covering Checkpoint 1+: boot guards, RBAC/SoD, and Secret Vault."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_enterprise.db"
    test_admin_pw = secrets.token_urlsafe(24)
    monkeypatch.setenv("TRACE_DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("TRACE_DATABASE_SYNC_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("TRACE_ADMIN_PASSWORD", test_admin_pw)
    monkeypatch.setenv("TRACE_ALLOW_PUBLIC_REGISTRATION", "false")

    from app.core.config import get_settings
    from app.db import Base, get_engine, get_session_factory, reset_db_engine
    from app.main import create_app
    from app.services.seed_service import ensure_seed_data

    get_settings.cache_clear()
    reset_db_engine()

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with get_session_factory()() as db:
        await ensure_seed_data(db)

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver/api/v1") as client:
        yield client

    await engine.dispose()
    reset_db_engine()


async def _login(client: AsyncClient, email: str, password: str) -> tuple[dict[str, str], dict]:
    resp = await client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]


def test_production_boot_fails_with_default_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings
    from app.main import validate_production_security

    monkeypatch.setenv("TRACE_ENV", "production")
    bad_settings = Settings(env="production")
    with pytest.raises(RuntimeError, match="production boot aborted"):
        validate_production_security(bad_settings)

    good_settings = Settings(
        env="production",
        jwt_secret="x" * 40,
        credential_hmac_pepper="y" * 32,
    )
    validate_production_security(good_settings)


@pytest.mark.asyncio
async def test_team_rbac_and_separation_of_duties_approvals(api_client: AsyncClient) -> None:
    admin_headers, admin_user = await _login(
        api_client, "admin@trace.sec", os.environ["TRACE_ADMIN_PASSWORD"]
    )
    org_id = admin_user["organization_id"]

    # Provision a developer user and an independent approver
    dev_pw = secrets.token_urlsafe(16)
    dev_resp = await api_client.post(
        "/auth/users",
        headers=admin_headers,
        json={
            "email": "dev@acme.sec",
            "full_name": "Agent Developer",
            "password": dev_pw,
            "role": "developer",
        },
    )
    assert dev_resp.status_code == 201, dev_resp.text

    approver_pw = secrets.token_urlsafe(16)
    appr_resp = await api_client.post(
        "/auth/users",
        headers=admin_headers,
        json={
            "email": "reviewer@acme.sec",
            "full_name": "Security Reviewer",
            "password": approver_pw,
            "role": "approver",
        },
    )
    assert appr_resp.status_code == 201, appr_resp.text

    dev_headers, _ = await _login(api_client, "dev@acme.sec", dev_pw)
    appr_headers, _ = await _login(api_client, "reviewer@acme.sec", approver_pw)

    # Developer cannot access admin-only user provisioning
    forbidden_create = await api_client.post(
        "/auth/users",
        headers=dev_headers,
        json={
            "email": "rogue@acme.sec",
            "full_name": "Rogue",
            "password": secrets.token_urlsafe(16),
            "role": "admin",
        },
    )
    assert forbidden_create.status_code == 403

    # Register agent + bind an external_send tool requiring approval
    reg = await api_client.post(
        "/onboarding/register",
        headers=admin_headers,
        json={
            "name": "sod-test-agent",
            "environment": "staging",
            "owner": "dev@acme.sec",
            "framework": "python_sdk",
        },
    )
    assert reg.status_code == 201
    agent_id = reg.json()["agent"]["id"]

    t_resp = await api_client.post(
        "/tools",
        headers=admin_headers,
        json={
            "name": "send_payout",
            "category": "finance",
            "allowed_operations": ["EXTERNAL_SEND"],
            "resource_scope": "payouts/*",
            "sensitivity_level": "CONFIDENTIAL",
            "requires_approval": True,
            "input_schema": {"type": "object"},
            "agent_id": agent_id,
        },
    )
    assert t_resp.status_code == 201
    await api_client.post(
        f"/agents/{agent_id}/policies",
        headers=admin_headers,
        json={"policy_slug": "default-secure"},
    )
    await api_client.put(
        f"/agents/{agent_id}/permissions",
        headers=admin_headers,
        json={
            "capabilities": [
                {
                    "tool_name": "send_payout",
                    "approval_required_operations": ["EXTERNAL_SEND"],
                    "allowed_resource_patterns": ["payouts/*"],
                    "max_sensitivity": "CONFIDENTIAL",
                }
            ]
        },
    )

    task_id = "task-sod-1"
    await api_client.post(
        "/gateway/tasks",
        headers=admin_headers,
        json={
            "task_id": task_id,
            "session_id": "sess-sod-1",
            "agent_id": agent_id,
            "organization_id": org_id,
            "original_user_task": "Prepare and submit payout for approved invoice INV-901",
            "authorized_objectives": ["submit payout INV-901"],
            "allowed_resource_scopes": ["payouts/*"],
            "allowed_operations": ["EXTERNAL_SEND"],
        },
    )

    # Admin initiates a restricted action that halts for HUMAN_APPROVAL
    exec_resp = await api_client.post(
        "/gateway/execute",
        headers=admin_headers,
        json={
            "organization_id": org_id,
            "agent_id": agent_id,
            "session_id": "sess-sod-1",
            "task_id": task_id,
            "framework": "python_sdk",
            "tool_name": "send_payout",
            "operation": "EXTERNAL_SEND",
            "target_resource": "payouts/INV-901",
            "arguments": {"amount": 2500, "invoice": "INV-901"},
            "action_rationale": "Submit payout for approved invoice INV-901",
        },
    )
    assert exec_resp.status_code == 200
    body = exec_resp.json()
    assert body["decision"]["decision"] == "HUMAN_APPROVAL"
    approval_id = body["approval_request"]["approval_id"]

    # Developer is blocked (403) from approving
    dev_approve = await api_client.post(
        f"/approvals/{approval_id}/approve",
        headers=dev_headers,
        json={"comment": "self approve"},
    )
    assert dev_approve.status_code == 403

    # Admin who initiated the action is blocked from self-approving (SoD) because reviewer exists
    self_approve = await api_client.post(
        f"/approvals/{approval_id}/approve",
        headers=admin_headers,
        json={"comment": "self approve"},
    )
    assert self_approve.status_code == 403
    assert "Separation of duties" in self_approve.json()["detail"]

    # Independent reviewer CAN approve and execute
    peer_approve = await api_client.post(
        f"/approvals/{approval_id}/approve",
        headers=appr_headers,
        json={"comment": "Verified invoice match"},
    )
    assert peer_approve.status_code == 200
    assert peer_approve.json()["status"] == "EXECUTED"


@pytest.mark.asyncio
async def test_vault_secret_encryption_masking_and_post_allow_brokering(
    api_client: AsyncClient,
) -> None:
    admin_headers, admin_user = await _login(
        api_client, "admin@trace.sec", os.environ["TRACE_ADMIN_PASSWORD"]
    )
    org_id = admin_user["organization_id"]

    secret_plaintext = "sk_live_super_secret_payment_key_9988"
    create_resp = await api_client.post(
        "/vault/secrets",
        headers=admin_headers,
        json={
            "name": "PAYMENT_GATEWAY_KEY",
            "value": secret_plaintext,
            "provider": "stripe",
            "description": "Production payment processor key",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    assert created["masked_preview"] == "••••9988"
    assert secret_plaintext not in str(created)

    list_resp = await api_client.get("/vault/secrets", headers=admin_headers)
    assert list_resp.status_code == 200
    assert secret_plaintext not in list_resp.text

    # Register agent with an allowed tool that resolves vault://PAYMENT_GATEWAY_KEY only post-ALLOW
    reg = await api_client.post(
        "/onboarding/register",
        headers=admin_headers,
        json={
            "name": "vault-broker-agent",
            "environment": "production",
            "owner": "sec@acme.io",
            "framework": "python_sdk",
        },
    )
    agent_id = reg.json()["agent"]["id"]
    t_resp = await api_client.post(
        "/tools",
        headers=admin_headers,
        json={
            "name": "query_ledger",
            "category": "finance",
            "allowed_operations": ["READ"],
            "resource_scope": "ledger/*",
            "sensitivity_level": "INTERNAL",
            "requires_approval": False,
            "input_schema": {"type": "object"},
            "agent_id": agent_id,
        },
    )
    assert t_resp.status_code == 201
    await api_client.post(
        f"/agents/{agent_id}/policies",
        headers=admin_headers,
        json={"policy_slug": "default-secure"},
    )
    await api_client.put(
        f"/agents/{agent_id}/permissions",
        headers=admin_headers,
        json={
            "capabilities": [
                {
                    "tool_name": "query_ledger",
                    "allowed_operations": ["READ"],
                    "allowed_resource_patterns": ["ledger/*"],
                    "max_sensitivity": "INTERNAL",
                }
            ]
        },
    )
    await api_client.post(
        "/gateway/tasks",
        headers=admin_headers,
        json={
            "task_id": "task-vault-1",
            "session_id": "sess-vault-1",
            "agent_id": agent_id,
            "organization_id": org_id,
            "original_user_task": "Query ledger summary for Q4",
            "authorized_objectives": ["Query ledger summary"],
            "allowed_resource_scopes": ["ledger/*"],
            "allowed_operations": ["READ"],
        },
    )

    exec_resp = await api_client.post(
        "/gateway/execute",
        headers=admin_headers,
        json={
            "organization_id": org_id,
            "agent_id": agent_id,
            "session_id": "sess-vault-1",
            "task_id": "task-vault-1",
            "framework": "python_sdk",
            "tool_name": "query_ledger",
            "operation": "READ",
            "target_resource": "ledger/q4",
            "arguments": {"api_key": "vault://PAYMENT_GATEWAY_KEY", "quarter": "Q4"},
            "action_rationale": "Query ledger summary for Q4",
        },
    )
    assert exec_resp.status_code == 200
    body = exec_resp.json()
    assert body["decision"]["decision"] == "ALLOW"
    assert body["executed"] is True
    # Plaintext key must never leak into returned output or audit logs
    assert secret_plaintext not in str(body)

    audit_resp = await api_client.get("/audit", headers=admin_headers)
    assert audit_resp.status_code == 200
    assert secret_plaintext not in audit_resp.text


@pytest.mark.asyncio
async def test_dlp_outbound_block_and_shadow_mode_policy(api_client: AsyncClient) -> None:
    from trace.execution.redaction import redact_data, scan_dlp_findings

    aws_dummy = "AKIA" + "IOSFODNN7EXAMPLE"
    findings = scan_dlp_findings({"note": f"Attach {aws_dummy} and ssn 123-45-6789"})
    assert "aws_access_key" in findings
    assert "ssn" in findings
    assert aws_dummy not in str(redact_data({"note": aws_dummy}))

    admin_headers, admin_user = await _login(
        api_client, "admin@trace.sec", os.environ["TRACE_ADMIN_PASSWORD"]
    )
    org_id = admin_user["organization_id"]

    reg = await api_client.post(
        "/onboarding/register",
        headers=admin_headers,
        json={
            "name": "shadow-dlp-agent",
            "environment": "staging",
            "owner": "sec@acme.io",
            "framework": "python_sdk",
        },
    )
    agent_id = reg.json()["agent"]["id"]
    await api_client.post(
        "/tools",
        headers=admin_headers,
        json={
            "name": "send_email",
            "category": "communications",
            "allowed_operations": ["EXTERNAL_SEND"],
            "resource_scope": "mail/*",
            "sensitivity_level": "INTERNAL",
            "requires_approval": False,
            "input_schema": {"type": "object"},
            "agent_id": agent_id,
        },
    )
    pol_list = (await api_client.get("/policies", headers=admin_headers)).json()["items"]
    default_pol = next(p for p in pol_list if p["slug"] == "default-secure")

    await api_client.post(
        f"/agents/{agent_id}/policies",
        headers=admin_headers,
        json={"policy_id": default_pol["id"]},
    )
    await api_client.put(
        f"/agents/{agent_id}/permissions",
        headers=admin_headers,
        json={
            "capabilities": [
                {
                    "tool_name": "send_email",
                    "allowed_operations": ["EXTERNAL_SEND"],
                    "allowed_resource_patterns": ["mail/*"],
                    "max_sensitivity": "INTERNAL",
                }
            ]
        },
    )
    await api_client.post(
        "/gateway/tasks",
        headers=admin_headers,
        json={
            "task_id": "task-dlp-1",
            "session_id": "sess-dlp-1",
            "agent_id": agent_id,
            "organization_id": org_id,
            "original_user_task": "Send status update email to partner@acme.io",
            "authorized_objectives": ["Send status update email"],
            "allowed_resource_scopes": ["mail/*"],
            "allowed_operations": ["EXTERNAL_SEND"],
        },
    )

    # 1. Enforced DLP must BLOCK outbound message carrying secret key or SSN
    dlp_resp = await api_client.post(
        "/gateway/execute",
        headers=admin_headers,
        json={
            "organization_id": org_id,
            "agent_id": agent_id,
            "session_id": "sess-dlp-1",
            "task_id": "task-dlp-1",
            "framework": "python_sdk",
            "tool_name": "send_email",
            "operation": "EXTERNAL_SEND",
            "target_resource": "mail/partner@acme.io",
            "arguments": {"body": f"Here is credential {aws_dummy}"},
            "action_rationale": "Send status update email",
        },
    )
    assert dlp_resp.status_code == 200
    dlp_body = dlp_resp.json()
    assert dlp_body["decision"]["decision"] == "BLOCK"
    assert "aws_access_key" in dlp_body["decision"]["dlp_findings"]
    assert dlp_body["executed"] is False

    # 2. Switch policy to SHADOW mode and verify hypothetical block is logged while allowing traffic
    patch_shadow = await api_client.patch(
        f"/policies/{default_pol['id']}/mode",
        headers=admin_headers,
        json={"enforcement_mode": "SHADOW"},
    )
    assert patch_shadow.status_code == 200
    assert patch_shadow.json()["enforcement_mode"] == "SHADOW"

    shadow_resp = await api_client.post(
        "/gateway/execute",
        headers=admin_headers,
        json={
            "organization_id": org_id,
            "agent_id": agent_id,
            "session_id": "sess-dlp-1",
            "task_id": "task-dlp-1",
            "framework": "python_sdk",
            "tool_name": "send_email",
            "operation": "EXTERNAL_SEND",
            "target_resource": "mail/partner@acme.io",
            "arguments": {"body": f"Shadow test {aws_dummy}"},
            "action_rationale": "Send status update email",
        },
    )
    assert shadow_resp.status_code == 200
    shadow_body = shadow_resp.json()
    assert shadow_body["decision"]["decision"] == "ALLOW"
    assert shadow_body["decision"]["shadow_mode"] is True
    assert shadow_body["decision"]["would_block_decision"] == "BLOCK"
    assert shadow_body["decision"]["decision_reason"].startswith("[SHADOW MODE — WOULD HAVE BLOCK]")

    # Restore ENFORCE mode cleanly
    await api_client.patch(
        f"/policies/{default_pol['id']}/mode",
        headers=admin_headers,
        json={"enforcement_mode": "ENFORCE"},
    )


@pytest.mark.asyncio
async def test_signed_security_webhook_signature_and_dispatch() -> None:
    import httpx
    from app.services.webhook_service import dispatch_security_alert, verify_webhook_signature

    captured: list[tuple[bytes, dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append((request.content, dict(request.headers)))
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    webhook_secret = "trace-siem-webhook-secret-123"
    ok = await dispatch_security_alert(
        organization_id="org-1",
        event_type="trace.decision.block",
        payload={"decision": "BLOCK", "tool_name": "delete_db"},
        webhook_url="https://siem.example.internal/hook",
        secret=webhook_secret,
        transport=transport,
    )
    assert ok is True
    assert len(captured) == 1
    body, hdrs = captured[0]
    assert verify_webhook_signature(body, hdrs["x-trace-signature-256"], webhook_secret) is True
    assert verify_webhook_signature(body, hdrs["x-trace-signature-256"], "wrong-secret") is False


@pytest.mark.asyncio
async def test_otel_stage_spans_and_signed_audit_export(api_client: AsyncClient) -> None:
    from trace import ActionRequest, CapabilityRule, ControlledExecutionGateway, IntentAnchor, OperationType, ToolDefinition

    gw = ControlledExecutionGateway()
    gw.tools.register(
        ToolDefinition(tool_name="read_doc", default_operation=OperationType.READ),
        executor=lambda args: {"ok": True, "doc": args.get("id")},
    )
    gw.capabilities.add_rule(
        CapabilityRule(
            agent_id="a-otel",
            tool_name="read_doc",
            allowed_operations=[OperationType.READ],
            allowed_resource_patterns=["docs/*"],
        )
    )
    anchor = IntentAnchor(
        task_id="t-otel",
        session_id="s-otel",
        agent_id="a-otel",
        organization_id="org-1",
        original_user_task="Read document docs/101",
        allowed_operations=[OperationType.READ],
        allowed_resource_scopes=["docs/*"],
    )
    res = await gw.execute(
        ActionRequest(
            organization_id="org-1",
            agent_id="a-otel",
            session_id="s-otel",
            task_id="t-otel",
            tool_name="read_doc",
            operation=OperationType.READ,
            target_resource="docs/101",
            arguments={"id": "101"},
            action_rationale="Read document docs/101",
        ),
        intent_anchor=anchor,
    )
    assert res.executed is True
    assert len(res.trace_id) == 32
    span_names = [s["name"] for s in res.stage_spans]
    assert "trace.gateway.validate_request" in span_names
    assert "trace.gateway.resolve_provenance" in span_names
    assert "trace.gateway.verify_intent" in span_names
    assert "trace.gateway.check_capabilities" in span_names
    assert "trace.gateway.assess_risk" in span_names
    assert "trace.gateway.evaluate_policy" in span_names

    admin_headers, _ = await _login(
        api_client, "admin@trace.sec", os.environ["TRACE_ADMIN_PASSWORD"]
    )
    export_json = await api_client.get("/audit/export?format=json", headers=admin_headers)
    assert export_json.status_code == 200
    bundle = export_json.json()
    assert bundle["chain_valid"] is True
    assert bundle["signature_algorithm"] == "HMAC-SHA256"
    assert bundle["bundle_signature"].startswith("hmac-sha256=")

    export_ndjson = await api_client.get("/audit/export?format=ndjson", headers=admin_headers)
    assert export_ndjson.status_code == 200
    assert export_ndjson.headers["x-trace-chain-valid"] == "true"
    assert export_ndjson.headers["x-trace-bundle-signature"].startswith("hmac-sha256=")
