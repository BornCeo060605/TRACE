"""In-process async event bus for live WebSocket and SSE security event streaming."""

from __future__ import annotations

import asyncio
import contextlib
from collections import defaultdict
from typing import Any


class SecurityEventBus:
    """Broadcasts security decisions, approvals, and incidents per organization."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, organization_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers[organization_id].add(queue)
        return queue

    def unsubscribe(self, organization_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers[organization_id].discard(queue)

    async def publish(self, organization_id: str, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(organization_id, set())):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            await queue.put(event)


event_bus = SecurityEventBus()
