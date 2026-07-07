"""GitHub API client for PR review operations."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class GitHubConfig:
    token: str = ""
    api_base: str = "https://api.github.com"

    @classmethod
    def from_env(cls) -> "GitHubConfig":
        return cls(token=os.getenv("GITHUB_TOKEN", ""))


class GitHubClient:
    """Minimal GitHub REST client for review agent operations."""

    def __init__(self, config: GitHubConfig | None = None) -> None:
        self.config = config or GitHubConfig.from_env()

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.config.token:
            headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def get_pr_files(self, owner: str, repo: str, pr_number: int) -> list[dict[str, Any]]:
        url = f"{self.config.api_base}/repos/{owner}/{repo}/pulls/{pr_number}/files"
        with httpx.Client(timeout=30.0) as client:
            response = client.get(url, headers=self._headers())
            response.raise_for_status()
            return response.json()

    def create_issue_comment(
        self, owner: str, repo: str, pr_number: int, body: str
    ) -> dict[str, Any]:
        url = f"{self.config.api_base}/repos/{owner}/{repo}/issues/{pr_number}/comments"
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, headers=self._headers(), json={"body": body})
            response.raise_for_status()
            return response.json()

    def create_check_run(
        self,
        owner: str,
        repo: str,
        *,
        head_sha: str,
        name: str,
        conclusion: str,
        summary: str,
        details: str = "",
    ) -> dict[str, Any]:
        url = f"{self.config.api_base}/repos/{owner}/{repo}/check-runs"
        payload = {
            "name": name,
            "head_sha": head_sha,
            "status": "completed",
            "conclusion": conclusion,
            "output": {"title": name, "summary": summary, "text": details},
        }
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, headers=self._headers(), json=payload)
            response.raise_for_status()
            return response.json()

    def add_labels(self, owner: str, repo: str, pr_number: int, labels: list[str]) -> list[dict]:
        url = f"{self.config.api_base}/repos/{owner}/{repo}/issues/{pr_number}/labels"
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, headers=self._headers(), json={"labels": labels})
            response.raise_for_status()
            return response.json()

    def request_reviewers(
        self, owner: str, repo: str, pr_number: int, reviewers: list[str]
    ) -> dict[str, Any]:
        url = f"{self.config.api_base}/repos/{owner}/{repo}/pulls/{pr_number}/requested_reviewers"
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, headers=self._headers(), json={"reviewers": reviewers})
            response.raise_for_status()
            return response.json()
