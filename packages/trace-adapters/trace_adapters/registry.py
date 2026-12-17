"""Adapter Registry mapping framework identifiers to TRACE adapter classes."""

from __future__ import annotations

from trace_sdk import TraceClient

from trace_adapters.autogen import AutoGenTraceAdapter
from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter
from trace_adapters.crewai import CrewAITraceAdapter
from trace_adapters.custom_python import CustomPythonAdapter
from trace_adapters.google_adk import GoogleADKTraceAdapter
from trace_adapters.langgraph import LangGraphTraceAdapter
from trace_adapters.openai_agents import OpenAIAgentsTraceAdapter
from trace_adapters.rest import RestAgentAdapter

ADAPTER_REGISTRY: dict[str, type[BaseFrameworkAdapter]] = {
    "langgraph": LangGraphTraceAdapter,
    "langchain": LangGraphTraceAdapter,
    "crewai": CrewAITraceAdapter,
    "autogen": AutoGenTraceAdapter,
    "openai_agents": OpenAIAgentsTraceAdapter,
    "google_adk": GoogleADKTraceAdapter,
    "custom_python": CustomPythonAdapter,
    "rest": RestAgentAdapter,
}


def get_adapter(framework: str, client: TraceClient) -> BaseFrameworkAdapter:
    key = framework.lower().strip()
    adapter_cls = ADAPTER_REGISTRY.get(key)
    if adapter_cls is None:
        raise ValueError(
            f"Unsupported framework '{framework}'. Supported: {sorted(ADAPTER_REGISTRY.keys())}"
        )
    return adapter_cls(client)


def list_adapter_coverages(client: TraceClient) -> list[AdapterCoverageReport]:
    seen: set[type[BaseFrameworkAdapter]] = set()
    reports: list[AdapterCoverageReport] = []
    for cls in ADAPTER_REGISTRY.values():
        if cls in seen:
            continue
        seen.add(cls)
        reports.append(cls(client).coverage_report())
    return reports
