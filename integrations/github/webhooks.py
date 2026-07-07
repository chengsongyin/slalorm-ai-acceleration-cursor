"""GitHub webhook verification and parsing."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from typing import Any


@dataclass
class PullRequestEvent:
    action: str
    owner: str
    repo: str
    pr_number: int
    title: str
    head_sha: str
    base_ref: str
    sender: str

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "PullRequestEvent":
        pr = payload.get("pull_request", {})
        repo = payload.get("repository", {})
        return cls(
            action=payload.get("action", ""),
            owner=repo.get("owner", {}).get("login", ""),
            repo=repo.get("name", ""),
            pr_number=pr.get("number", 0),
            title=pr.get("title", ""),
            head_sha=pr.get("head", {}).get("sha", ""),
            base_ref=pr.get("base", {}).get("ref", ""),
            sender=payload.get("sender", {}).get("login", ""),
        )


def verify_signature(
    payload_body: bytes, signature_header: str | None, secret: str | None = None
) -> bool:
    secret = secret or os.getenv("GITHUB_WEBHOOK_SECRET", "")
    if not secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), payload_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", signature_header)


def parse_webhook(payload_body: bytes) -> tuple[str, dict[str, Any]]:
    payload = json.loads(payload_body)
    event_type = payload.get("_event_type", "unknown")
    return event_type, payload
