"""Provenance and source intelligence contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from trace.contracts.enums import SourceClassification, TrustLevel
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


class SourceRecord(BaseModel):
    """Represents a discrete piece of context or data ingested by an agent."""

    source_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    task_id: str
    classification: SourceClassification
    trust_level: TrustLevel
    origin_uri: str = ""
    origin_label: str = ""
    content_hash: str = ""
    content_preview: str = ""
    parent_source_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class ProvenanceEdge(BaseModel):
    """Directed lineage relationship between sources or from a source to an action."""

    edge_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    task_id: str
    from_id: str
    to_id: str
    relationship: str = "DERIVED_FROM"  # DERIVED_FROM | SUMMARIZED_FROM | INFLUENCED_ACTION
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class SourceEvidence(BaseModel):
    """Evaluated provenance summary attached to a security decision."""

    influencing_source_ids: list[str] = Field(default_factory=list)
    lineage_chain: list[str] = Field(default_factory=list)
    classifications: list[SourceClassification] = Field(default_factory=list)
    lowest_trust_level: TrustLevel = TrustLevel.TRUSTED
    has_untrusted_influence: bool = False
    untrusted_origins: list[str] = Field(default_factory=list)
    instruction_injection_signals: list[str] = Field(default_factory=list)
    notes: str = ""
