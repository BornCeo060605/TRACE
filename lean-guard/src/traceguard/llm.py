"""A small OpenAI-style chat client used by the assistant and the scope planner.

Providers: Groq (cloud), Gemini (Google, OpenAI-compatible endpoint), local (LM Studio on this Mac).
Keys come from the repo's .env (GROQ_API_KEYS / GROQ_API_KEY, GEMINI_API_KEY); they are never printed.
GROQ_API_KEYS may hold more than one key, separated by commas; they are used in turn.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]  # lean-guard/
REPO_ROOT = ROOT.parent  # where .env and .git live
URLS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "local": "http://localhost:1234/v1/chat/completions",  # LM Studio; nothing leaves the Mac
}


class LLMError(RuntimeError):
    """The model could not be reached (rate limit on every key, network, server error)."""


def load_env(path: Path = REPO_ROOT / ".env") -> None:
    """Copy KEY=value lines from .env into os.environ (existing variables win). Prints nothing."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip().strip('"').strip("'")
        if key and val and key not in os.environ:
            os.environ[key] = val


def keys_for(provider: str) -> list[str]:
    if provider == "local":
        return []
    load_env()
    name = "GEMINI" if provider == "gemini" else "GROQ"
    seen: list[str] = []
    for var in (f"{name}_API_KEYS", f"{name}_API_KEY"):
        for k in os.getenv(var, "").split(","):
            if k.strip() and k.strip() not in seen:
                seen.append(k.strip())
    if not seen:
        raise LLMError(f"No {name}_API_KEY in .env")
    return seen


class ChatClient:
    def __init__(self, provider: str, model: str, timeout: float = 600.0) -> None:
        if provider not in URLS:
            raise ValueError(f"unknown provider {provider!r}")
        self.provider, self.model, self.timeout = provider, model, timeout
        self.url = URLS[provider]
        self.keys = keys_for(provider)
        self._idx = 0
        self._lock = threading.Lock()

    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             response_format: dict | None = None) -> dict:
        """One call; returns the assistant message dict (content, tool_calls). Raises LLMError."""
        body: dict[str, Any] = {"model": self.model, "messages": messages}
        if tools:
            body["tools"], body["tool_choice"] = tools, "auto"
        if response_format:
            body["response_format"] = response_format
        switches = 0
        for attempt in range(12):
            with self._lock:
                idx = self._idx
            key = self.keys[idx] if self.keys else "local-no-key"
            try:
                r = httpx.post(self.url, headers={"Authorization": f"Bearer {key}"}, json=body,
                               timeout=self.timeout)
            except httpx.HTTPError as exc:
                if attempt >= 2:
                    raise LLMError(f"network error: {type(exc).__name__}") from exc
                time.sleep(5)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                wait = float(r.headers.get("retry-after", 0) or 0) or min(60, 5 * (attempt + 1))
                if wait > 120 and self.keys:  # a daily limit: move to the next key
                    with self._lock:
                        if self._idx == idx:
                            self._idx = (idx + 1) % len(self.keys)
                    switches += 1
                    if switches >= len(self.keys):
                        raise LLMError(f"all {len(self.keys)} keys hit their daily limit")
                    continue
                time.sleep(wait)
                continue
            if r.status_code != 200:
                raise LLMError(f"HTTP {r.status_code}: {r.text[:300]}")
            return r.json()["choices"][0]["message"]
        raise LLMError("gave up after repeated rate limits / server errors")
