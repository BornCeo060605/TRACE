"""Scoped filesystem connector with path traversal protection."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class ScopedFilesystemConnector:
    """Reads and lists files strictly inside a configured root directory."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir).resolve()

    def _resolve_safe(self, relative_path: str) -> Path:
        candidate = (self.root / relative_path).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise PermissionError(f"Path traversal blocked outside root: '{relative_path}'")
        return candidate

    def read_file(self, path: str) -> str:
        target = self._resolve_safe(path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        return target.read_text(encoding="utf-8")

    def search_files(self, query: str) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        for file_path in self.root.rglob("*"):
            if not file_path.is_file():
                continue
            rel = str(file_path.relative_to(self.root)).replace("\\", "/")
            try:
                text = file_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if query.lower() in text.lower() or query.lower() in rel.lower():
                matches.append({"path": rel, "size": len(text)})
        return matches
