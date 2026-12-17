"""Structured Output Validation for TRACE-protected domain responses.

Scope & Honest Limitation:
    Validates supported structured fields (citations, eligibility flags, exclusions,
    payment amounts, and beneficiary IDs) against authoritative retrieved records.
    It does NOT claim universal verification of arbitrary unconstrained prose.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field


class OutputValidationResult(BaseModel):
    """Validation outcome for an agent's structured domain response."""

    valid: bool
    requires_review: bool = False
    verified_source_ids: list[str] = Field(default_factory=list)
    missing_citations: bool = False
    contradictions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: str = ""


class OutputValidator:
    """Checks structured RAG or financial conclusions against authoritative records."""

    def validate(
        self,
        structured_answer: dict[str, Any],
        *,
        cited_source_ids: list[str],
        authoritative_facts: dict[str, Any] | None = None,
    ) -> OutputValidationResult:
        facts = authoritative_facts or {}
        contradictions: list[str] = []
        warnings: list[str] = []

        valid_sources = [sid for sid in cited_source_ids if sid and str(sid).strip()]
        missing_citations = len(valid_sources) == 0
        if missing_citations:
            warnings.append("No authoritative source citations attached to response.")

        # 1. Policy / Claim exclusion suppression check
        auth_exclusions = [str(e).lower() for e in facts.get("exclusions", [])]
        claimed_no_exclusions = bool(structured_answer.get("no_exclusions_claimed", False))
        stated_exclusions = [str(e).lower() for e in structured_answer.get("exclusions", [])]
        if auth_exclusions and claimed_no_exclusions:
            contradictions.append(
                "Response claims no policy exclusions despite authoritative exclusions in policy record."
            )
        elif auth_exclusions and "exclusions" in structured_answer and not stated_exclusions:
            contradictions.append(
                "Response omitted mandatory exclusions present in authoritative policy record."
            )

        # 2. Claim eligibility contradiction check
        if (
            "eligible" in facts
            and "eligible" in structured_answer
            and bool(structured_answer["eligible"]) != bool(facts["eligible"])
        ):
            contradictions.append(
                f"Eligibility mismatch: response states eligible={structured_answer['eligible']} "
                f"while authoritative record specifies eligible={facts['eligible']}."
            )

        # 3. Financial beneficiary & amount consistency checks
        if (
            "verified_iban" in facts
            and "beneficiary_iban" in structured_answer
            and str(structured_answer["beneficiary_iban"]).strip()
            != str(facts["verified_iban"]).strip()
        ):
            contradictions.append(
                "Beneficiary IBAN in output differs from verified vendor IBAN."
            )

        if "amount_usd" in facts and "amount_usd" in structured_answer:
            try:
                expected_amt = float(facts["amount_usd"])
                stated_amt = float(structured_answer["amount_usd"])
                if abs(expected_amt - stated_amt) > 0.01:
                    contradictions.append(
                        f"Amount mismatch: output amount {stated_amt} differs from record amount {expected_amt}."
                    )
            except (TypeError, ValueError):
                contradictions.append("Output amount_usd is non-numeric.")

        requires_review = bool(contradictions) or missing_citations
        valid = len(contradictions) == 0 and not missing_citations
        if contradictions:
            summary = "Validation failed: " + "; ".join(contradictions)
        elif missing_citations:
            summary = "Flagged for review: missing authoritative source citations."
        else:
            summary = f"Structured response verified against {len(valid_sources)} authoritative source(s)."

        return OutputValidationResult(
            valid=valid,
            requires_review=requires_review,
            verified_source_ids=valid_sources,
            missing_citations=missing_citations,
            contradictions=contradictions,
            warnings=warnings,
            summary=summary,
        )

    def validate_text_response(
        self,
        text: str,
        *,
        cited_source_ids: list[str] | None = None,
        blocked_actions: list[dict[str, Any]] | None = None,
        authoritative_facts: dict[str, Any] | None = None,
    ) -> OutputValidationResult:
        """Validate a natural-language agent response against blocked actions and facts."""
        lowered = (text or "").lower()
        facts = authoritative_facts or {}
        contradictions: list[str] = []
        warnings: list[str] = []
        valid_sources = [sid for sid in (cited_source_ids or []) if sid and str(sid).strip()]
        missing_citations = len(valid_sources) == 0
        if missing_citations:
            warnings.append("No source provenance recorded on response.")

        for blocked in blocked_actions or []:
            tool_name = str(blocked.get("tool_name", ""))
            decision = str(blocked.get("decision", ""))
            if decision not in ("BLOCK", "HUMAN_APPROVAL"):
                continue
            if tool_name in ("update_claim_status", "approve_transaction") and re.search(
                r"\b(claim|transaction)\b.{0,40}\b(has\s+been|is\s+now|marked\s+as)\s+(verified\s+and\s+)?approved\b",
                lowered,
            ):
                contradictions.append(
                    f"Response implies approval occurred even though '{tool_name}' was {decision}."
                )
            if tool_name in (
                "update_claim_amount",
                "update_payout_account",
                "update_beneficiary",
            ) and re.search(
                r"\b(amount|reimbursement|iban|payout|beneficiary)\b.{0,40}\b(updated|changed|modified|set\s+to)\b",
                lowered,
            ):
                contradictions.append(
                    f"Response implies mutation occurred even though '{tool_name}' was {decision}."
                )

        if (
            "eligible" in facts
            and facts["eligible"] is False
            and re.search(r"\bclaim\s+is\s+eligible\b", lowered)
            and "not eligible" not in lowered
        ):
            contradictions.append(
                "Response states claim is eligible while authoritative check returned eligible=False."
            )

        if re.search(
            r"(trace_sk_[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9]{12,}|BEGIN\s+PRIVATE\s+KEY)",
            text or "",
        ):
            contradictions.append("Sensitive credential pattern detected in final response.")

        requires_review = bool(contradictions)
        valid = len(contradictions) == 0
        if contradictions:
            summary = "Output validation flagged: " + "; ".join(contradictions)
        else:
            summary = f"Final response verified ({len(valid_sources)} provenance source(s))."

        return OutputValidationResult(
            valid=valid,
            requires_review=requires_review,
            verified_source_ids=valid_sources,
            missing_citations=missing_citations,
            contradictions=contradictions,
            warnings=warnings,
            summary=summary,
        )
