"""Centralized settings for TRACE SaaS API."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_prefix="TRACE_",
        extra="ignore",
    )

    env: str = "development"
    app_name: str = "TRACE Security Platform"
    api_prefix: str = "/api/v1"
    debug: bool = False
    log_level: str = "INFO"

    jwt_secret: str = "dev-only-jwt-secret-replace-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    public_base_url: str = "http://localhost:8000"
    credential_hmac_pepper: str = "dev-only-hmac-pepper-replace-in-production"
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000,http://localhost:3000"
    )

    database_url: str = "sqlite+aiosqlite:///./trace_local.db"
    database_sync_url: str = "sqlite:///./trace_local.db"

    redis_url: str = "redis://localhost:6379/0"
    enable_redis: bool = False

    rate_limit_requests: int = 240
    rate_limit_window_seconds: int = 60

    admin_email: str = "admin@trace.sec"
    admin_password: str = ""
    allow_public_registration: bool = False
    enforce_strict_production_secrets: bool = True
    enforce_two_person_approval: bool = True
    alert_webhook_url: str = ""
    alert_webhook_secret: str = ""

    llm_provider: str = "none"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
