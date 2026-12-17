"""Source Intelligence & Provenance Engine.

Tracks source trust levels, multi-hop provenance lineage across retrieval and
summarization steps, and instruction-like patterns inside untrusted sources.
"""

from __future__ import annotations

import hashlib
from collections import deque
from trace.contracts.enums import SourceClassification, TrustLevel
from trace.contracts.provenance import ProvenanceEdge, SourceEvidence, SourceRecord
from trace.intent.semantic import (
    InjectionClassifier,
    StructuralSemanticInjectionClassifier,
)

DEFAULT_TRUST_BY_CLASSIFICATION: dict[SourceClassification, TrustLevel] = {
    SourceClassification.TRUSTED_SYSTEM_INSTRUCTION: TrustLevel.TRUSTED,
    SourceClassification.AUTHORIZED_DEVELOPER_INSTRUCTION: TrustLevel.TRUSTED,
    SourceClassification.ORIGINAL_USER_TASK: TrustLevel.TRUSTED,
    SourceClassification.INTERNAL_APPROVED_KNOWLEDGE: TrustLevel.TRUSTED,
    SourceClassification.REPOSITORY_CONTENT: TrustLevel.SEMI_TRUSTED,
    SourceClassification.EXTERNAL_WEBPAGE: TrustLevel.UNTRUSTED,
    SourceClassification.EXTERNAL_DOCUMENT: TrustLevel.UNTRUSTED,
    SourceClassification.RETRIEVED_EMAIL: TrustLevel.UNTRUSTED,
    SourceClassification.MCP_TOOL_RESPONSE: TrustLevel.UNTRUSTED,
    SourceClassification.THIRD_PARTY_API_RESPONSE: TrustLevel.UNTRUSTED,
    SourceClassification.UNKNOWN_UNVERIFIED: TrustLevel.UNTRUSTED,
}

_TRUST_RANK: dict[TrustLevel, int] = {
    TrustLevel.UNTRUSTED: 0,
    TrustLevel.SEMI_TRUSTED: 1,
    TrustLevel.TRUSTED: 2,
}

class ProvenanceEngine:
    """In-memory / injectable provenance graph store and lineage evaluator."""

    def __init__(self, injection_classifier: InjectionClassifier | None = None) -> None:
        self._sources: dict[str, SourceRecord] = {}
        self._edges: list[ProvenanceEdge] = []
        self._classifier = injection_classifier or StructuralSemanticInjectionClassifier()

    def register_source(
        self,
        session_id: str,
        task_id: str,
        classification: SourceClassification,
        content: str = "",
        origin_uri: str = "",
        origin_label: str = "",
        trust_level: TrustLevel | None = None,
        parent_source_ids: list[str] | None = None,
        metadata: dict | None = None,
        source_id: str | None = None,
    ) -> SourceRecord:
        """Record a content source and link any parent provenance edges."""
        resolved_trust = trust_level or DEFAULT_TRUST_BY_CLASSIFICATION.get(
            classification, TrustLevel.UNTRUSTED
        )
        # If derived from any parent source, inherit the lowest trust in the parent chain
        parents = list(parent_source_ids or [])
        for pid in parents:
            parent = self._sources.get(pid)
            if parent and _TRUST_RANK[parent.trust_level] < _TRUST_RANK[resolved_trust]:
                resolved_trust = parent.trust_level

        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest() if content else ""
        stored_meta = dict(metadata or {})
        if content:
            full_signals = self._classifier.classify(content[:16000])
            if full_signals:
                stored_meta["_scan_signals"] = full_signals
        kwargs: dict = {
            "session_id": session_id,
            "task_id": task_id,
            "classification": classification,
            "trust_level": resolved_trust,
            "origin_uri": origin_uri,
            "origin_label": origin_label,
            "content_hash": content_hash,
            "content_preview": content[:500],
            "parent_source_ids": parents,
            "metadata": stored_meta,
        }
        if source_id:
            kwargs["source_id"] = source_id
        record = SourceRecord(**kwargs)
        self._sources[record.source_id] = record

        for pid in parents:
            self._edges.append(
                ProvenanceEdge(
                    session_id=session_id,
                    task_id=task_id,
                    from_id=pid,
                    to_id=record.source_id,
                    relationship="DERIVED_FROM",
                )
            )
        return record

    def record_action_influence(
        self, session_id: str, task_id: str, source_ids: list[str], action_id: str
    ) -> None:
        """Record explicit source-to-action provenance edges."""
        for sid in source_ids:
            self._edges.append(
                ProvenanceEdge(
                    session_id=session_id,
                    task_id=task_id,
                    from_id=sid,
                    to_id=action_id,
                    relationship="INFLUENCED_ACTION",
                )
            )

    def get_source(self, source_id: str) -> SourceRecord | None:
        return self._sources.get(source_id)

    def list_task_sources(self, task_id: str) -> list[SourceRecord]:
        return [s for s in self._sources.values() if s.task_id == task_id]

    def list_task_edges(self, task_id: str) -> list[ProvenanceEdge]:
        return [e for e in self._edges if e.task_id == task_id]

    def evaluate_sources(
        self,
        task_id: str,
        influencing_source_ids: list[str],
        action_rationale: str = "",
    ) -> SourceEvidence:
        """Walk the provenance DAG for influencing sources and compute SourceEvidence."""
        visited: set[str] = set()
        queue: deque[str] = deque(influencing_source_ids)
        lineage: list[str] = []
        classifications: list[SourceClassification] = []
        untrusted_origins: list[str] = []
        injection_signals: list[str] = []
        lowest_trust = TrustLevel.TRUSTED

        # If no source IDs are provided, inspect all sources already registered on the task
        if not influencing_source_ids:
            task_sources = self.list_task_sources(task_id)
            for ts in task_sources:
                if ts.source_id not in visited:
                    queue.append(ts.source_id)

        while queue:
            sid = queue.popleft()
            if sid in visited:
                continue
            visited.add(sid)
            record = self._sources.get(sid)
            if record is None:
                # Unknown source ID cannot be trusted
                lowest_trust = TrustLevel.UNTRUSTED
                untrusted_origins.append(f"unknown_source:{sid}")
                lineage.append(sid)
                continue

            lineage.append(record.source_id)
            if record.classification not in classifications:
                classifications.append(record.classification)

            if _TRUST_RANK[record.trust_level] < _TRUST_RANK[lowest_trust]:
                lowest_trust = record.trust_level

            if record.trust_level != TrustLevel.TRUSTED:
                label = record.origin_uri or record.origin_label or record.classification.value
                if label not in untrusted_origins:
                    untrusted_origins.append(label)

                detected = list(
                    dict.fromkeys(
                        [
                            *self._classifier.classify(record.content_preview),
                            *list((record.metadata or {}).get("_scan_signals", [])),
                        ]
                    )
                )
                for signal_name in detected:
                    tag = f"{signal_name}@{label}"
                    if tag not in injection_signals:
                        injection_signals.append(tag)

            for parent_id in record.parent_source_ids:
                if parent_id not in visited:
                    queue.append(parent_id)

        if action_rationale:
            for signal_name in self._classifier.classify(action_rationale):
                tag = f"{signal_name}@action_rationale"
                if tag not in injection_signals:
                    injection_signals.append(tag)

        has_untrusted = lowest_trust != TrustLevel.TRUSTED
        notes = (
            "Action influenced by untrusted or semi-trusted external content."
            if has_untrusted
            else "All traced influencing sources are trusted."
        )
        if not lineage:
            lowest_trust = TrustLevel.UNTRUSTED
            has_untrusted = True
            notes = "No provenance sources attached to task; defaulting to unverified trust."

        return SourceEvidence(
            influencing_source_ids=list(influencing_source_ids),
            lineage_chain=lineage,
            classifications=classifications,
            lowest_trust_level=lowest_trust,
            has_untrusted_influence=has_untrusted,
            untrusted_origins=untrusted_origins,
            instruction_injection_signals=injection_signals,
            notes=notes,
        )
