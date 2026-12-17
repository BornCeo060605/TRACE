"""TRACE Framework Adapters."""

from trace_adapters.autogen import AutoGenTraceAdapter
from trace_adapters.base import AdapterCoverageReport, BaseFrameworkAdapter, ToolSpec
from trace_adapters.crewai import CrewAITraceAdapter
from trace_adapters.custom_python import CustomPythonAdapter
from trace_adapters.google_adk import GoogleADKTraceAdapter
from trace_adapters.langgraph import LangGraphTraceAdapter
from trace_adapters.openai_agents import OpenAIAgentsTraceAdapter
from trace_adapters.registry import ADAPTER_REGISTRY, get_adapter, list_adapter_coverages
from trace_adapters.rest import RestAgentAdapter, RestToolCallPayload

__all__ = [
    "ADAPTER_REGISTRY",
    "AdapterCoverageReport",
    "AutoGenTraceAdapter",
    "BaseFrameworkAdapter",
    "CrewAITraceAdapter",
    "CustomPythonAdapter",
    "GoogleADKTraceAdapter",
    "LangGraphTraceAdapter",
    "OpenAIAgentsTraceAdapter",
    "RestAgentAdapter",
    "RestToolCallPayload",
    "ToolSpec",
    "get_adapter",
    "list_adapter_coverages",
]
