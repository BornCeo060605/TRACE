"""TRACE SaaS FastAPI Application entrypoint."""

from __future__ import annotations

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
    security_events,
    tools,
)
from app.core.config import get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.db import Base, get_engine, get_session_factory  # noqa: E402
from app.middleware.security import RateLimitMiddleware, SecurityHeadersMiddleware  # noqa: E402
from app.services.seed_service import ensure_seed_data  # noqa: E402


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    logger = configure_logging(settings.log_level)
    if settings.env.lower() == "production" and (
        "dev-only" in settings.jwt_secret
        or "change-me" in settings.jwt_secret
        or "dev-only" in settings.credential_hmac_pepper
        or "change-me" in settings.credential_hmac_pepper
    ):
        logger.warning(
            "TRACE is running with default development secrets while TRACE_ENV=production. "
            "Set strong TRACE_JWT_SECRET and TRACE_CREDENTIAL_HMAC_PEPPER before serving production traffic."
        )
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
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
