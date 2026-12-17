"""Sandboxed SQLite/SQL database connector with read-only query enforcement option."""

from __future__ import annotations

import sqlite3
from typing import Any


class ScopedDatabaseConnector:
    """Executes parameterized queries against an isolated SQLite database."""

    def __init__(self, db_path: str = ":memory:", *, read_only: bool = True) -> None:
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.read_only = read_only

    def setup_schema(self, ddl: str) -> None:
        self.conn.executescript(ddl)
        self.conn.commit()

    def query(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        normalized = sql.strip().upper()
        if self.read_only and not normalized.startswith("SELECT"):
            raise PermissionError("Read-only database connector permits only SELECT queries.")
        cur = self.conn.execute(sql, params or [])
        return [dict(row) for row in cur.fetchall()]
