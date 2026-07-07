"""GitHub integration tests."""

from __future__ import annotations

import hashlib
import hmac

from integrations.github.app import GitHubReviewHandler
from integrations.github.webhooks import PullRequestEvent, verify_signature


def test_verify_webhook_signature():
    secret = "test-secret"
    body = b'{"test": true}'
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_signature(body, sig, secret=secret)
    assert not verify_signature(body, "sha256=invalid", secret=secret)


def test_pull_request_event_parsing():
    payload = {
        "action": "opened",
        "pull_request": {
            "number": 42,
            "title": "Add feature",
            "head": {"sha": "abc123"},
            "base": {"ref": "main"},
        },
        "repository": {"name": "payment-api", "owner": {"login": "payments-team"}},
        "sender": {"login": "dev1"},
    }
    event = PullRequestEvent.from_payload(payload)
    assert event.pr_number == 42
    assert event.owner == "payments-team"


def test_review_handler_without_token():
    handler = GitHubReviewHandler()
    event = PullRequestEvent(
        action="opened",
        owner="org",
        repo="repo",
        pr_number=1,
        title="Test",
        head_sha="sha",
        base_ref="main",
        sender="dev",
    )
    files = [
        {
            "filename": "README.md",
            "status": "modified",
            "patch": "@@ -1 +1,2 @@\n+# update\n",
        }
    ]
    result = handler.handle_pr_event(event, files=files)
    assert not result.posted_comment
    assert result.review_result["risk_tier"]
