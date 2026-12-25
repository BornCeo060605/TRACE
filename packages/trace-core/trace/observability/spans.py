"""Zero-dependency OpenTelemetry-structured span builder for TRACE Security Graph stages."""

from __future__ import annotations

import secrets
import time
from typing import Any


def new_trace_id() -> str:
    """Return a W3C Trace-Context 32-char lowercase hex trace ID."""
    return secrets.token_hex(16)


def new_span_id() -> str:
    """Return a W3C Trace-Context 16-char lowercase hex span ID."""
    return secrets.token_hex(8)


def emit_otel_span_if_available(
    *,
    name: str,
    attributes: dict[str, Any],
    status: str = "OK",
) -> None:
    """Forward span to OpenTelemetry SDK when configured, no-op otherwise."""
    try:
        from opentelemetry import trace as otel_trace  # type: ignore[import-not-found]
        from opentelemetry.trace import Status, StatusCode  # type: ignore[import-not-found]
    except ImportError:
        return
    tracer = otel_trace.get_tracer("trace.security_gateway")
    with tracer.start_as_current_span(name) as span:
        for key, val in attributes.items():
            if isinstance(val, (str, bool, int, float)):
                span.set_attribute(f"trace.{key}", val)
        span.set_status(Status(StatusCode.OK if status == "OK" else StatusCode.ERROR))


def build_stage_span(
    *,
    trace_id: str,
    name: str,
    started_perf: float,
    started_unix_ns: int | None = None,
    attributes: dict[str, Any] | None = None,
    status: str = "OK",
    parent_span_id: str | None = None,
) -> dict[str, Any]:
    """Create a W3C / OpenTelemetry-compatible span summary dict."""
    ended_unix_ns = time.time_ns()
    duration_ms = round(max((time.perf_counter() - started_perf) * 1000, 0.0), 3)
    start_ns = started_unix_ns or max(ended_unix_ns - int(duration_ms * 1_000_000), 0)
    attrs = attributes or {}
    emit_otel_span_if_available(name=f"trace.gateway.{name}", attributes=attrs, status=status)
    return {
        "trace_id": trace_id,
        "span_id": new_span_id(),
        "parent_span_id": parent_span_id,
        "name": f"trace.gateway.{name}",
        "start_time_unix_nano": start_ns,
        "end_time_unix_nano": ended_unix_ns,
        "duration_ms": duration_ms,
        "status": status,
        "attributes": attrs,
    }
