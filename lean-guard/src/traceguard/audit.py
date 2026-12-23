"""Hash-chained audit log. Each event stores the hash of the one before it, so changing, deleting
or reordering any past event makes verify() return False. (It shows tampering; it does not stop
someone who rewrites the whole chain AND keeps no copy of the last hash.)"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .shapes import AuditEvent


def hash_event(event: AuditEvent) -> str:
    """SHA-256 over the event's canonical JSON (sorted keys), leaving out event_hash itself."""
    body = event.model_dump(mode="json", exclude={"event_hash"})
    canonical = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AuditLog:
    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    def append(self, event: AuditEvent) -> AuditEvent:
        event.prev_hash = self.events[-1].event_hash if self.events else "GENESIS"
        event.event_hash = hash_event(event)
        self.events.append(event)
        return event

    def verify(self) -> bool:
        """Recompute every hash and every link. True only if nothing was touched."""
        prev = "GENESIS"
        for event in self.events:
            if event.prev_hash != prev or event.event_hash != hash_event(event):
                return False
            prev = event.event_hash
        return True

    def to_jsonl(self, path: str | Path) -> None:
        """Write one JSON event per line."""
        with open(path, "w", encoding="utf-8") as f:
            for event in self.events:
                f.write(event.model_dump_json() + "\n")
