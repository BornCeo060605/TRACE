"""Configurable OpenAI-compatible LLM client with automatic multi-key, model & provider rotation."""

from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx


def _load_env_fallback() -> None:
    """Load root .env values into os.environ (without overriding existing vars)."""
    candidates = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parents[4] / ".env",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ and val:
                os.environ[key] = val
        break


def _collect_keys(plural_var: str, single_var: str, prefix: str) -> list[str]:
    """Collect deduplicated API keys from `<NAME>_KEYS`, `<NAME>_KEY`, and `<NAME>_KEY_1..9`."""
    seen: set[str] = set()
    ordered: list[str] = []

    def _add(raw: str) -> None:
        for part in raw.split(","):
            k = part.strip()
            if k and k not in seen:
                seen.add(k)
                ordered.append(k)

    _add(os.getenv(plural_var, ""))
    _add(os.getenv(single_var, ""))
    for i in range(1, 10):
        _add(os.getenv(f"{prefix}_{i}", ""))
        _add(os.getenv(f"{prefix}{i}", ""))
    return ordered


@dataclass
class LLMConfig:
    provider: str
    model: str
    base_url: str
    api_key: str
    api_keys: list[str] = field(default_factory=list)
    fallback_targets: list[LLMConfig] = field(default_factory=list)
    temperature: float = 0.0
    timeout_seconds: float = 45.0


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMCompletion:
    content: str
    tool_calls: list[LLMToolCall] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    latency_ms: float = 0.0
    key_slot: int = 0
    rotations_triggered: int = 0
    raw_message: dict[str, Any] = field(default_factory=dict)


def resolve_llm_config(preferred_provider: str | None = None) -> LLMConfig:
    """Resolve Groq/OpenAI endpoints and full rotation key pools from environment variables."""
    _load_env_fallback()
    provider = (preferred_provider or os.getenv("TRACE_LLM_PROVIDER") or "").strip().lower()

    groq_keys = _collect_keys("GROQ_API_KEYS", "GROQ_API_KEY", "GROQ_API_KEY")
    openai_keys = _collect_keys("OPENAI_API_KEYS", "OPENAI_API_KEY", "OPENAI_API_KEY")
    for extra_key in os.getenv("LLM_ROTATION_KEYS", "").split(","):
        k = extra_key.strip()
        if k and k not in openai_keys:
            openai_keys.append(k)
    openrouter_keys = _collect_keys("OPENROUTER_API_KEYS", "OPENROUTER_API_KEY", "OPENROUTER_API_KEY")

    groq_model = (
        os.getenv("TRACE_GROQ_MODEL", "openai/gpt-oss-20b").strip() or "openai/gpt-oss-20b"
    )
    groq_alt_models = [
        m.strip()
        for m in os.getenv(
            "TRACE_GROQ_FALLBACK_MODELS", "openai/gpt-oss-120b,qwen/qwen3.8-27b"
        ).split(",")
        if m.strip() and m.strip() != groq_model
    ]
    groq_base = os.getenv("TRACE_GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    openai_model = os.getenv("TRACE_OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    openai_base = os.getenv("TRACE_OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    openrouter_model = (
        os.getenv("TRACE_OPENROUTER_MODEL", "openai/gpt-4o-mini").strip() or "openai/gpt-4o-mini"
    )
    openrouter_base = os.getenv("TRACE_OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip(
        "/"
    )

    groq_cfgs = [
        LLMConfig(
            provider="groq",
            model=m,
            base_url=groq_base,
            api_key=groq_keys[0],
            api_keys=groq_keys,
        )
        for m in ([groq_model, *groq_alt_models] if groq_keys else [])
    ]
    groq_cfg = groq_cfgs[0] if groq_cfgs else None
    openai_cfg = (
        LLMConfig(
            provider="openai",
            model=openai_model,
            base_url=openai_base,
            api_key=openai_keys[0],
            api_keys=openai_keys,
        )
        if openai_keys
        else None
    )
    openrouter_cfg = (
        LLMConfig(
            provider="openrouter",
            model=openrouter_model,
            base_url=openrouter_base,
            api_key=openrouter_keys[0],
            api_keys=openrouter_keys,
        )
        if openrouter_keys
        else None
    )

    if provider in ("", "auto", "none", "groq"):
        primary = groq_cfg or openai_cfg or openrouter_cfg
        secondary_list = (
            [
                *groq_cfgs[1:],
                *([openai_cfg] if openai_cfg else []),
                *([openrouter_cfg] if openrouter_cfg else []),
            ]
            if primary is groq_cfg
            else ([openrouter_cfg] if openrouter_cfg and primary is openai_cfg else [])
        )
    else:
        primary = openai_cfg or openrouter_cfg or groq_cfg
        secondary_list = [
            *([openrouter_cfg] if openrouter_cfg and primary is openai_cfg else []),
            *groq_cfgs,
        ]

    if primary is None:
        raise RuntimeError(
            "No live LLM API key configured. Set GROQ_API_KEY/GROQ_API_KEYS or "
            "OPENAI_API_KEY/OPENAI_API_KEYS in .env."
        )
    primary.fallback_targets = [c for c in secondary_list if c is not None]
    return primary


class OpenAICompatibleToolLLM:
    """Async tool-calling client that rotates API keys & falls back across providers on rate/quota limits."""

    _RATE_LIMIT_CODES = frozenset({429, 502, 503})
    _AUTH_ERROR_CODES = frozenset({401, 402, 403})

    def __init__(
        self, config: LLMConfig | None = None, preferred_provider: str | None = None
    ) -> None:
        self.config = config or resolve_llm_config(preferred_provider=preferred_provider)
        self._cursor: int = 0
        self._dead_keys: set[str] = set()

    def _build_candidate_chain(self) -> list[tuple[str, str, str, str, int]]:
        """Ordered `(provider, base_url, model, api_key, key_slot)` live rotation candidates."""
        candidates: list[tuple[str, str, str, str, int]] = []
        targets = [self.config, *self.config.fallback_targets]
        for cfg in targets:
            pool = cfg.api_keys or ([cfg.api_key] if cfg.api_key else [])
            if not pool:
                continue
            start = self._cursor % len(pool) if cfg is self.config else 0
            for offset in range(len(pool)):
                slot = (start + offset) % len(pool)
                key = pool[slot]
                if key not in self._dead_keys:
                    candidates.append((cfg.provider, cfg.base_url, cfg.model, key, slot))
        return candidates

    async def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMCompletion:
        t0 = time.perf_counter()
        last_error = ""
        rotations = 0
        data: dict[str, Any] | None = None
        used_provider = ""
        used_model = ""
        used_slot = 0

        async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
            for round_idx in range(3):
                candidates = self._build_candidate_chain()
                if not candidates:
                    raise RuntimeError(f"All API key candidates unavailable ({last_error}).")

                retry_wait = 0.0
                for provider, base_url, model, api_key, slot in candidates:
                    payload: dict[str, Any] = {
                        "model": model,
                        "messages": messages,
                        "temperature": self.config.temperature,
                        "max_tokens": 2048,
                    }
                    if tools:
                        payload["tools"] = tools
                        payload["tool_choice"] = "auto"

                    headers = {
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    }
                    try:
                        resp = await client.post(
                            f"{base_url}/chat/completions",
                            json=payload,
                            headers=headers,
                        )
                    except httpx.TransportError as exc:
                        last_error = f"{provider}[slot={slot}] transport error: {exc}"
                        rotations += 1
                        self._cursor += 1
                        retry_wait = max(retry_wait, 1.5)
                        continue
                    if resp.status_code in self._AUTH_ERROR_CODES:
                        self._dead_keys.add(api_key)
                        last_error = (
                            f"{provider}[slot={slot}] HTTP {resp.status_code}: invalid/revoked key"
                        )
                        rotations += 1
                        self._cursor += 1
                        continue

                    if resp.status_code in self._RATE_LIMIT_CODES:
                        last_error = (
                            f"{provider}[slot={slot}] HTTP {resp.status_code}: {resp.text[:200]}"
                        )
                        rotations += 1
                        self._cursor += 1
                        try:
                            hdrs = getattr(resp, "headers", {}) or {}
                            ra = float(hdrs.get("retry-after", "0"))
                        except (TypeError, ValueError):
                            ra = 0.0
                        retry_wait = max(retry_wait, min(15.0, max(2.5, ra)))
                        continue

                    if resp.status_code in (400, 404):
                        last_error = f"{provider}[{model}] HTTP {resp.status_code}: {resp.text[:160]}"
                        rotations += 1
                        self._cursor += 1
                        continue

                    if resp.status_code >= 400:
                        raise RuntimeError(
                            f"LLM provider '{provider}' returned HTTP {resp.status_code}: {resp.text[:300]}"
                        )
                    data = resp.json()
                    used_provider = provider
                    used_model = model
                    used_slot = slot
                    break

                if data is not None:
                    break
                if round_idx < 2 and retry_wait > 0:
                    await asyncio.sleep(retry_wait)
                else:
                    break

        if data is None:
            raise RuntimeError(f"All API key candidates exhausted ({last_error})")

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        choice = data["choices"][0]["message"]
        parsed_calls: list[LLMToolCall] = []
        for idx, tc in enumerate(choice.get("tool_calls") or []):
            fn = tc.get("function", {})
            raw_args = fn.get("arguments", "{}")
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args or {})
            except json.JSONDecodeError:
                args = {"_raw": str(raw_args)}
            parsed_calls.append(
                LLMToolCall(
                    id=tc.get("id") or f"call_{idx}",
                    name=fn.get("name", ""),
                    arguments=args if isinstance(args, dict) else {"value": args},
                )
            )

        return LLMCompletion(
            content=choice.get("content") or "",
            tool_calls=parsed_calls,
            provider=used_provider,
            model=used_model,
            latency_ms=latency_ms,
            key_slot=used_slot,
            rotations_triggered=rotations,
            raw_message=choice,
        )
