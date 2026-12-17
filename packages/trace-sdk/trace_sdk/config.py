"""TRACE SDK configuration."""

from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel, Field


class TraceConfig(BaseModel):
    """Configuration for connecting an AI agent to TRACE."""

    agent_id: str
    organization_id: str = "default-org"
    api_key: str = Field(default_factory=lambda: os.getenv("TRACE_API_KEY", ""))
    base_url: str = Field(
        default_factory=lambda: os.getenv("TRACE_BASE_URL", "http://localhost:8000/api/v1")
    )
    environment: Literal["development", "staging", "production"] = "development"
    mode: Literal["remote", "embedded"] = "remote"
    fail_closed: bool = True
    timeout_seconds: float = 10.0
