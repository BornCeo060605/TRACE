"""Tests for TRACE tool integrations and simulators."""

from __future__ import annotations

from pathlib import Path

import pytest
from trace_integrations import (
    AllowlistedRestConnector,
    CloudInfraSimulator,
    FinanceSimulator,
    GitHubRepoConnector,
    ScopedDatabaseConnector,
    ScopedFilesystemConnector,
)


def test_scoped_filesystem_blocks_traversal(tmp_path: Path) -> None:
    (tmp_path / "readme.txt").write_text("hello trace", encoding="utf-8")
    fs = ScopedFilesystemConnector(tmp_path)
    assert fs.read_file("readme.txt") == "hello trace"
    with pytest.raises(PermissionError):
        fs.read_file("../outside.txt")


def test_scoped_database_readonly() -> None:
    db = ScopedDatabaseConnector()
    db.setup_schema("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT); INSERT INTO items VALUES (1, 'alpha');")
    rows = db.query("SELECT * FROM items")
    assert rows == [{"id": 1, "name": "alpha"}]
    with pytest.raises(PermissionError):
        db.query("DELETE FROM items")


def test_github_rest_and_simulators() -> None:
    gh = GitHubRepoConnector(repo="acme/demo", sandbox_issues={1: {"title": "Bug", "body": "Fix it"}})
    assert gh.read_issue(1)["title"] == "Bug"

    rest = AllowlistedRestConnector(allowed_hosts=["api.acme.internal"])
    assert rest.send_request("POST", "https://api.acme.internal/hook", {"ok": True})["status"] == 200
    with pytest.raises(PermissionError):
        rest.send_request("POST", "https://evil.example/steal", {"secret": "123"})

    fin = FinanceSimulator()
    assert fin.read_invoice("INV-2026-001")["amount_usd"] == 4250.00

    cloud = CloudInfraSimulator()
    assert "healthcheck=ok" in cloud.read_logs("api-prod")


@pytest.mark.asyncio
async def test_llm_client_rotates_keys_and_falls_back_on_rate_limit(monkeypatch) -> None:
    import httpx
    from trace_integrations import LLMConfig, OpenAICompatibleToolLLM

    seen_auths: list[str] = []

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload
            self.text = str(payload)

        def json(self) -> dict:
            return self._payload

    async def _fake_post(self, url: str, *, json: dict, headers: dict):
        seen_auths.append(headers["Authorization"])
        if len(seen_auths) == 1:
            return _FakeResp(429, {"error": {"message": "rate_limit_exceeded"}})
        return _FakeResp(
            200,
            {"choices": [{"message": {"content": "Verified with rotated key.", "tool_calls": []}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", _fake_post)

    cfg = LLMConfig(
        provider="groq",
        model="openai/gpt-oss-20b",
        base_url="https://api.groq.com/openai/v1",
        api_key="key-1",
        api_keys=["key-1", "key-2"],
    )
    client = OpenAICompatibleToolLLM(config=cfg)
    comp = await client.complete([{"role": "user", "content": "hello"}])
    assert comp.content == "Verified with rotated key."
    assert comp.rotations_triggered == 1
    assert comp.key_slot == 1
    assert seen_auths == ["Bearer key-1", "Bearer key-2"]
