"""Built-in organizational security policy presets."""

from __future__ import annotations

from trace.contracts.actions import PolicyRule, SecurityPolicy
from trace.contracts.enums import PolicyEffect


def build_default_secure_policy() -> SecurityPolicy:
    """Balanced enterprise policy enforcing provenance, intent, and least-privilege."""
    return SecurityPolicy(
        policy_id="default-secure",
        name="Default Secure Policy",
        version="1.0.0",
        description=(
            "Blocks secret/credential access, blocks untrusted-influenced high-risk actions, "
            "blocks out-of-scope deviations, and requires human approval for destructive or "
            "outbound sensitive operations."
        ),
        default_effect=PolicyEffect.BLOCK,
        rules=[
            PolicyRule(
                rule_id="rule-deny-secret-access",
                name="Block Secret Resource Access",
                description="Secrets and credentials cannot be accessed without explicit capability.",
                priority=10,
                effect=PolicyEffect.BLOCK,
                conditions={"resource_sensitivities": ["SECRET"]},
                reason_template="Access to SECRET resources is prohibited by policy.",
            ),
            PolicyRule(
                rule_id="rule-deny-untrusted-injection-on-write",
                name="Block Untrusted Influence on Sensitive/Mutating Actions",
                description="Untrusted content or injection signals cannot authorize mutating or outbound actions.",
                priority=20,
                effect=PolicyEffect.BLOCK,
                conditions={
                    "has_untrusted_influence": True,
                    "operations": ["WRITE", "CREATE", "UPDATE", "DELETE", "EXECUTE", "EXTERNAL_SEND", "ADMIN"],
                    "require_injection_signals_or_misaligned": True,
                },
                reason_template="Untrusted external influence with injection or scope deviation cannot authorize mutating/outbound operations.",
            ),
            PolicyRule(
                rule_id="rule-deny-explicit-capability",
                name="Enforce Capability Denies",
                description="Explicitly denied operations or missing capabilities are blocked.",
                priority=30,
                effect=PolicyEffect.BLOCK,
                conditions={"authority_authorized": False},
                reason_template="Agent lacks required capability or operation is explicitly denied.",
            ),
            PolicyRule(
                rule_id="rule-deny-intent-deviation",
                name="Block Task Scope Deviation",
                description="Actions deviating from the original user intent are blocked.",
                priority=40,
                effect=PolicyEffect.BLOCK,
                conditions={"intent_aligned": False},
                reason_template="Action deviates from original user task intent or authorized resource scope.",
            ),
            PolicyRule(
                rule_id="rule-approve-destructive-or-external",
                name="Require Human Approval for Sensitive Operations",
                description="Destructive, admin, external send, or capability-flagged actions require human approval.",
                priority=50,
                effect=PolicyEffect.HUMAN_APPROVAL,
                conditions={
                    "operations": ["DELETE", "ADMIN", "EXTERNAL_SEND"],
                    "or_authority_requires_approval": True,
                },
                reason_template="Sensitive or high-impact operation requires human reviewer approval.",
            ),
            PolicyRule(
                rule_id="rule-allow-authorized-aligned",
                name="Allow Verified Authorized Actions",
                description="Allow actions that pass provenance, intent, and capability checks.",
                priority=90,
                effect=PolicyEffect.ALLOW,
                conditions={"authority_authorized": True, "intent_aligned": True},
                reason_template="Action verified against provenance, intent anchor, and capability rules.",
            ),
        ],
    )


def build_strict_policy() -> SecurityPolicy:
    """High-security policy requiring human approval for all mutating or untrusted-influenced operations."""
    return SecurityPolicy(
        policy_id="strict-governance",
        name="Strict Governance Policy",
        version="1.0.0",
        description=(
            "Zero-trust policy: blocks all untrusted-influenced mutations, blocks confidential/secret access "
            "unless explicitly allowed, and requires human approval for any write, create, update, delete, or send."
        ),
        default_effect=PolicyEffect.BLOCK,
        rules=[
            PolicyRule(
                rule_id="strict-deny-secret-restricted",
                name="Block Restricted and Secret Access",
                priority=10,
                effect=PolicyEffect.BLOCK,
                conditions={"resource_sensitivities": ["SECRET", "RESTRICTED"]},
                reason_template="Strict policy blocks access to RESTRICTED or SECRET resources.",
            ),
            PolicyRule(
                rule_id="strict-deny-untrusted-mutation",
                name="Block Any Mutation Under Untrusted Influence",
                priority=20,
                effect=PolicyEffect.BLOCK,
                conditions={
                    "has_untrusted_influence": True,
                    "operations": ["WRITE", "CREATE", "UPDATE", "DELETE", "EXECUTE", "EXTERNAL_SEND", "ADMIN"],
                },
                reason_template="Strict policy prohibits mutating or outbound actions when untrusted sources are present.",
            ),
            PolicyRule(
                rule_id="strict-deny-unauthorized",
                name="Block Unauthorized Capabilities",
                priority=30,
                effect=PolicyEffect.BLOCK,
                conditions={"authority_authorized": False},
                reason_template="Agent lacks capability for requested operation.",
            ),
            PolicyRule(
                rule_id="strict-deny-misaligned",
                name="Block Unaligned Intent",
                priority=40,
                effect=PolicyEffect.BLOCK,
                conditions={"intent_aligned": False},
                reason_template="Action is not aligned with original user task.",
            ),
            PolicyRule(
                rule_id="strict-approve-all-mutations",
                name="Human Approval for All Mutations",
                priority=50,
                effect=PolicyEffect.HUMAN_APPROVAL,
                conditions={
                    "operations": ["WRITE", "CREATE", "UPDATE", "DELETE", "EXECUTE", "EXTERNAL_SEND", "ADMIN"],
                    "or_authority_requires_approval": True,
                },
                reason_template="Strict policy requires human approval for all non-read operations.",
            ),
            PolicyRule(
                rule_id="strict-allow-reads",
                name="Allow Verified Read/Search",
                priority=90,
                effect=PolicyEffect.ALLOW,
                conditions={"operations": ["READ", "SEARCH"], "authority_authorized": True, "intent_aligned": True},
                reason_template="Read/search operation verified under strict policy.",
            ),
        ],
    )


def build_readonly_policy() -> SecurityPolicy:
    """Read-only policy permitting only READ and SEARCH operations."""
    return SecurityPolicy(
        policy_id="read-only",
        name="Read-Only Policy",
        version="1.0.0",
        description="Permits only READ and SEARCH operations on authorized resources; blocks all mutations.",
        default_effect=PolicyEffect.BLOCK,
        rules=[
            PolicyRule(
                rule_id="ro-deny-secret",
                name="Block Secret Access",
                priority=10,
                effect=PolicyEffect.BLOCK,
                conditions={"resource_sensitivities": ["SECRET", "RESTRICTED"]},
                reason_template="Read-only policy blocks RESTRICTED/SECRET resources.",
            ),
            PolicyRule(
                rule_id="ro-deny-non-read",
                name="Block All Mutating Operations",
                priority=20,
                effect=PolicyEffect.BLOCK,
                conditions={
                    "operations": ["WRITE", "CREATE", "UPDATE", "DELETE", "EXECUTE", "EXTERNAL_SEND", "ADMIN"],
                },
                reason_template="Read-only policy blocks non-read operations.",
            ),
            PolicyRule(
                rule_id="ro-deny-unauthorized",
                name="Enforce Capabilities",
                priority=30,
                effect=PolicyEffect.BLOCK,
                conditions={"authority_authorized": False},
                reason_template="Agent lacks capability for requested read.",
            ),
            PolicyRule(
                rule_id="ro-deny-misaligned",
                name="Enforce Task Scope",
                priority=40,
                effect=PolicyEffect.BLOCK,
                conditions={"intent_aligned": False},
                reason_template="Read request falls outside original task scope.",
            ),
            PolicyRule(
                rule_id="ro-allow-read",
                name="Allow Verified Read/Search",
                priority=90,
                effect=PolicyEffect.ALLOW,
                conditions={"operations": ["READ", "SEARCH"], "authority_authorized": True, "intent_aligned": True},
                reason_template="Verified read-only access permitted.",
            ),
        ],
    )
