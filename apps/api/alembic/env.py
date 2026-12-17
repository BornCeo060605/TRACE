"""Alembic migration environment for TRACE."""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
_TRACE_CORE = str(_REPO_ROOT / "packages" / "trace-core")
if Path(_TRACE_CORE).exists() and _TRACE_CORE not in sys.path:
    sys.path.insert(0, _TRACE_CORE)

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.db import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_sync_url() -> str:
    env_url = os.getenv("TRACE_DATABASE_SYNC_URL")
    if env_url:
        return env_url
    return get_settings().database_sync_url


def run_migrations_offline() -> None:
    url = get_sync_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    cfg = config.get_section(config.config_ini_section, {})
    cfg["sqlalchemy.url"] = get_sync_url()
    connectable = engine_from_config(
        cfg,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
