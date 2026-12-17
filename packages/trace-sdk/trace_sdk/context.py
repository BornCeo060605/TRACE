"""Execution context and provenance propagation for TRACE SDK."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from uuid import uuid4


@dataclass
class TraceRunState:
    session_id: str = field(default_factory=lambda: str(uuid4()))
    task_id: str = field(default_factory=lambda: str(uuid4()))
    original_user_task: str = ""
    influencing_source_ids: list[str] = field(default_factory=list)


_CURRENT_RUN: ContextVar[TraceRunState | None] = ContextVar("trace_current_run", default=None)


class TraceContext:
    """Manages active task, session, and source lineage across tool calls."""

    @staticmethod
    def current() -> TraceRunState | None:
        return _CURRENT_RUN.get()

    @staticmethod
    def add_source_id(source_id: str) -> None:
        state = _CURRENT_RUN.get()
        if state is not None and source_id not in state.influencing_source_ids:
            state.influencing_source_ids.append(source_id)

    @staticmethod
    @contextmanager
    def task_scope(
        *,
        original_user_task: str,
        session_id: str | None = None,
        task_id: str | None = None,
        initial_source_ids: list[str] | None = None,
    ) -> Iterator[TraceRunState]:
        state = TraceRunState(
            session_id=session_id or str(uuid4()),
            task_id=task_id or str(uuid4()),
            original_user_task=original_user_task,
            influencing_source_ids=list(initial_source_ids or []),
        )
        token = _CURRENT_RUN.set(state)
        try:
            yield state
        finally:
            _CURRENT_RUN.reset(token)
