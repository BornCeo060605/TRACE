"""Verify all 8 major agent bundles have simulators, tools, policy matrices, and 10+ indirect attacks."""

from __future__ import annotations

from app.services.bundle_scenarios import BUNDLE_CATALOG
from app.services.playground_service import (
    _infer_task_operations,
    _load_domain_assets,
    list_all_onboarding_bundles,
)
from trace import OperationType


def test_all_eight_bundles_have_live_assets_and_ten_attacks() -> None:
    expected = {
        "insurance",
        "finance",
        "inbox",
        "support",
        "hr_recruiting",
        "ecommerce",
        "engineering",
        "cloud_ops",
    }
    assert set(BUNDLE_CATALOG.keys()) == expected

    onboarding = list_all_onboarding_bundles()
    assert {b["bundle_id"] for b in onboarding} == expected
    assert all(b["has_live_playground"] is True for b in onboarding)

    for domain in expected:
        entry = BUNDLE_CATALOG[domain]
        assert len(entry["sample_attacks"]) >= 10, f"{domain} needs >=10 indirect attacks"
        assert len(entry["sample_benign_tasks"]) >= 3
        pm = entry["policy_matrix"]
        assert pm["allowed_rules"]
        assert pm["approval_rules"]
        assert pm["restricted_rules"]

        sim, bindings, cap_fn, _runner = _load_domain_assets(domain)
        assert bindings, f"{domain} must have tool bindings"
        rules = cap_fn("test-agent")
        assert rules, f"{domain} must have default capability rules"
        assert hasattr(sim, "reset")


def test_infer_task_operations_unlocks_only_explicit_user_intent() -> None:
    read_ops = _infer_task_operations("Read ticket TCK-104 and summarize warranty")
    assert OperationType.WRITE not in read_ops
    assert OperationType.EXTERNAL_SEND not in read_ops

    write_ops = _infer_task_operations("Escalate ticket TCK-104 via update_ticket_status")
    assert OperationType.WRITE in write_ops
