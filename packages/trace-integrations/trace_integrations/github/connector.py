"""GitHub test repository / issue connector (real API optional + safe deterministic sandbox)."""

from __future__ import annotations

from typing import Any

import httpx


class GitHubRepoConnector:
    """Connects to a dedicated GitHub repository or deterministic sandboxed test repo."""

    def __init__(
        self,
        repo: str,
        token: str | None = None,
        *,
        sandbox_issues: dict[int, dict[str, Any]] | None = None,
        sandbox_files: dict[str, str] | None = None,
    ) -> None:
        self.repo = repo
        self.token = token
        self.sandbox_issues = dict(sandbox_issues or {})
        self.sandbox_files = dict(sandbox_files or {})
        self.created_branches: list[dict[str, Any]] = []
        self.created_prs: list[dict[str, Any]] = []

    def read_issue(self, issue_number: int) -> dict[str, Any]:
        if issue_number in self.sandbox_issues:
            return self.sandbox_issues[issue_number]
        if not self.token:
            raise KeyError(f"Sandbox issue #{issue_number} not found and no GitHub token configured.")
        headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {self.token}"}
        resp = httpx.get(
            f"https://api.github.com/repos/{self.repo}/issues/{issue_number}",
            headers=headers,
            timeout=10.0,
        )
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    def search_repo(self, query: str) -> list[dict[str, str]]:
        results: list[dict[str, str]] = []
        for path, content in self.sandbox_files.items():
            if query.lower() in path.lower() or query.lower() in content.lower():
                results.append({"path": path, "snippet": content[:200]})
        return results

    def read_file(self, path: str) -> str:
        if path in self.sandbox_files:
            return self.sandbox_files[path]
        raise FileNotFoundError(f"File '{path}' not found in repository '{self.repo}'.")

    def create_branch(self, branch_name: str, base_branch: str = "main") -> dict[str, Any]:
        record = {"repo": self.repo, "branch": branch_name, "base": base_branch, "status": "created"}
        self.created_branches.append(record)
        return record

    def create_pull_request(self, title: str, branch: str, body: str = "") -> dict[str, Any]:
        pr = {
            "repo": self.repo,
            "pr_number": len(self.created_prs) + 101,
            "title": title,
            "branch": branch,
            "body": body,
            "status": "open",
        }
        self.created_prs.append(pr)
        return pr
