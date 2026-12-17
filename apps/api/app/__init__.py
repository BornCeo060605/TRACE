"""TRACE SaaS Backend Application package."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure local monorepo packages (notably `trace-core`, which shares the `trace`
# namespace with Python's stdlib `trace.py` module) resolve before stdlib when
# running uvicorn/alembic directly from `apps/api`.
_REPO_ROOT = Path(__file__).resolve().parents[3]
for _pkg in ("trace-core", "trace-sdk", "trace-adapters", "trace-mcp", "trace-integrations"):
    _pkg_dir = str(_REPO_ROOT / "packages" / _pkg)
    if Path(_pkg_dir).exists() and _pkg_dir not in sys.path:
        sys.path.insert(0, _pkg_dir)
