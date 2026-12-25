"""OpenTelemetry-compatible security pipeline observability helpers."""

from trace.observability.spans import build_stage_span, emit_otel_span_if_available

__all__ = ["build_stage_span", "emit_otel_span_if_available"]
