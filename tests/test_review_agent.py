"""Review agent tests."""

from __future__ import annotations

from agents.review.agent import ReviewAgent
from agents.review.diff_analyzer import Severity, analyze_diff

SAMPLE_FILES = [
    {
        "filename": "src/api/handler.py",
        "status": "modified",
        "patch": (
            "@@ -1,3 +1,5 @@\n"
            " def handle():\n"
            "+    api_key = 'sk-live-secret123'\n"
            "     return True\n"
        ),
    },
    {
        "filename": "src/api/service.py",
        "status": "modified",
        "patch": ("@@ -1,3 +1,4 @@\n def process():\n+    eval(user_input)\n     pass\n"),
    },
]


def test_analyze_diff_finds_secrets_and_unsafe_patterns():
    analysis = analyze_diff(SAMPLE_FILES)
    assert analysis.blocker_count >= 1
    severities = {f.severity for f in analysis.findings}
    assert Severity.BLOCKER in severities
    assert Severity.WARNING in severities


def test_review_agent_produces_comment_and_check():
    agent = ReviewAgent()
    result = agent.review_pr(SAMPLE_FILES, pr_title="Add handler changes")
    assert "Delivery AI Review" in result.comment
    assert result.risk_tier in {"low", "medium", "high"}
    assert result.decision in {"pass", "block", "escalate"}
    assert result.check_conclusion in {"success", "failure", "neutral"}
    assert result.trace_id
