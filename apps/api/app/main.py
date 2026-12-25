"""TRACE SaaS FastAPI Application entrypoint."""

from __future__ import annotations

import contextlib
import sys
from contextlib import asynccontextmanager
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
for _pkg in ("trace-core", "trace-sdk", "trace-adapters", "trace-mcp", "trace-integrations"):
    _pkg_path = str(_REPO_ROOT / "packages" / _pkg)
    if _pkg_path not in sys.path:
        sys.path.insert(0, _pkg_path)

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.api.v1 import (  # noqa: E402
    agents,
    analytics,
    approvals,
    audit,
    auth,
    gateway,
    integrations,
    onboarding,
    permissions,
    playground,
    policies,
    redteam,
    scim,
    security_events,
    sso,
    tools,
    vault,
)
from app.core.config import get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.db import Base, get_engine, get_session_factory  # noqa: E402
from app.middleware.security import RateLimitMiddleware, SecurityHeadersMiddleware  # noqa: E402
from app.services.seed_service import ensure_seed_data  # noqa: E402


def validate_production_security(settings_obj: object) -> None:
    """Fail closed if production starts with dev/short JWT or HMAC cryptographic secrets."""
    env_val = str(getattr(settings_obj, "env", "development") or "development").lower()
    if env_val != "production":
        return
    if not bool(getattr(settings_obj, "enforce_strict_production_secrets", True)):
        return
    weak_markers = ("dev-only", "change-me")
    jwt_secret = str(getattr(settings_obj, "jwt_secret", "") or "")
    hmac_pepper = str(getattr(settings_obj, "credential_hmac_pepper", "") or "")
    if (
        len(jwt_secret) < 32
        or any(marker in jwt_secret.lower() for marker in weak_markers)
        or len(hmac_pepper) < 24
        or any(marker in hmac_pepper.lower() for marker in weak_markers)
    ):
        raise RuntimeError(
            "TRACE production boot aborted: TRACE_JWT_SECRET (>=32 chars) and "
            "TRACE_CREDENTIAL_HMAC_PEPPER (>=24 chars) must be strong non-default values when TRACE_ENV=production."
        )


async def ensure_schema_extensions(conn: object) -> None:
    """Apply safe additive column migrations for pre-existing SQLite/PostgreSQL tables."""
    statements = [
        "ALTER TABLE policy_versions ADD COLUMN enforcement_mode VARCHAR(16) NOT NULL DEFAULT 'ENFORCE'",
    ]
    for stmt in statements:
        with contextlib.suppress(Exception):
            await conn.execute(text(stmt))  # type: ignore[attr-defined]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    validate_production_security(settings)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await ensure_schema_extensions(conn)
    async with get_session_factory()() as db:
        await ensure_seed_data(db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="TRACE — Trust, Risk & Action Control Engine",
        description="Universal AI Agent Security & Governance SaaS Platform API",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.api_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(agents.router, prefix=prefix)
    app.include_router(onboarding.router, prefix=prefix)
    app.include_router(integrations.router, prefix=prefix)
    app.include_router(tools.router, prefix=prefix)
    app.include_router(policies.router, prefix=prefix)
    app.include_router(permissions.router, prefix=prefix)
    app.include_router(gateway.router, prefix=prefix)
    app.include_router(approvals.router, prefix=prefix)
    app.include_router(security_events.router, prefix=prefix)
    app.include_router(audit.router, prefix=prefix)
    app.include_router(redteam.router, prefix=prefix)
    app.include_router(analytics.router, prefix=prefix)
    app.include_router(playground.router, prefix=prefix)
    app.include_router(vault.router, prefix=prefix)
    app.include_router(sso.router, prefix=prefix)
    app.include_router(scim.router, prefix=prefix)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "trace-api"}

    # Serve built TRACE Console SPA directly if apps/console/dist exists
    dist_dir = Path(__file__).resolve().parents[2] / "console" / "dist"
    if not dist_dir.exists():
        dist_dir = Path(__file__).resolve().parents[3] / "apps" / "console" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="console-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path in ("docs", "redoc", "openapi.json"):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = dist_dir / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
