"""Tests for multi-agent review architecture."""

from __future__ import annotations

from pathlib import Path

from agents.review.agent import ReviewAgent
from agents.review.aggregator import ResultAggregator, ReviewDecision
from agents.review.diff_analyzer import Severity, analyze_diff
from agents.review.feedback import FeedbackCollector, LearningStore
from agents.review.orchestrator import ReviewOrchestrator
from agents.review.subagents.diff_compare import DiffCompareAgent
from agents.review.subagents.security import SecurityAgent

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

CLEAN_FILES = [
    {
        "filename": "docs/readme.md",
        "status": "modified",
        "patch": "@@ -1 +1,2 @@\n+# update\n",
    },
]


def test_diff_compare_agent_scope_only():
    agent = DiffCompareAgent()
    result = agent.analyze(SAMPLE_FILES)
    dimensions = {f.dimension for f in result.findings}
    assert "security" not in dimensions or not any(
        f.severity == Severity.BLOCKER for f in result.findings
    )


def test_security_agent_gate_triggers_on_secrets():
    agent = SecurityAgent()
    result = agent.analyze(SAMPLE_FILES)
    assert result.gate_triggered
    assert result.blocker_count >= 1
    assert any(f.severity == Severity.BLOCKER for f in result.findings)


def test_security_agent_parses_sarif():
    sarif = {
        "runs": [
            {
                "results": [
                    {
                        "level": "error",
                        "message": {"text": "SQL injection"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "src/db.py"},
                                    "region": {"startLine": 10},
                                }
                            }
                        ],
                    }
                ]
            }
        ]
    }
    result = SecurityAgent().analyze([], sarif=sarif)
    assert result.gate_triggered
    assert result.blocker_count == 1


def test_aggregator_security_veto_blocks_pass():
    diff = DiffCompareAgent().analyze(CLEAN_FILES)
    security = SecurityAgent().analyze(SAMPLE_FILES)
    from agents.review.subagents.active_review import ActiveReviewResult

    active = ActiveReviewResult()
    aggregated = ResultAggregator().aggregate(diff, security, active, risk_tier="low")
    assert aggregated.decision == ReviewDecision.BLOCK
    assert aggregated.security_gate_triggered


def test_aggregator_pass_on_clean_pr():
    diff = DiffCompareAgent().analyze(CLEAN_FILES)
    security = SecurityAgent().analyze(CLEAN_FILES)
    from agents.review.subagents.active_review import ActiveReviewResult

    active = ActiveReviewResult()
    aggregated = ResultAggregator().aggregate(diff, security, active, risk_tier="low")
    assert aggregated.decision == ReviewDecision.PASS


def test_aggregator_escalate_on_high_risk():
    diff = DiffCompareAgent().analyze(CLEAN_FILES)
    security = SecurityAgent().analyze(CLEAN_FILES)
    from agents.review.subagents.active_review import ActiveReviewResult

    active = ActiveReviewResult()
    aggregated = ResultAggregator().aggregate(diff, security, active, risk_tier="high")
    assert aggregated.decision == ReviewDecision.ESCALATE


def test_review_orchestrator_parallel_run():
    orchestrator = ReviewOrchestrator()
    result = orchestrator.run(SAMPLE_FILES, pr_title="Test PR")
    assert result.trace_id
    assert result.aggregated.decision == ReviewDecision.BLOCK
    assert "diff_compare" in result.subagent_results
    assert "security" in result.subagent_results
    assert "active_review" in result.subagent_results


def test_analyze_diff_backward_compatible():
    analysis = analyze_diff(SAMPLE_FILES)
    assert analysis.blocker_count >= 1


def test_review_agent_produces_decision_and_comment():
    agent = ReviewAgent()
    result = agent.review_pr(SAMPLE_FILES, pr_title="Add handler changes")
    assert "Delivery AI Review" in result.comment
    assert result.decision == ReviewDecision.BLOCK.value
    assert result.check_conclusion == "failure"
    assert result.trace_id
    assert result.subagent_results


def test_feedback_collector_records_and_loads(tmp_path: Path):
    store = LearningStore(tmp_path / "feedback.jsonl")
    collector = FeedbackCollector(store=store)
    fb = collector.record(
        trace_id="abc123",
        pr="org/repo#1",
        finding_id="sec-001",
        dimension="security",
        verdict="accepted",
        reviewer="dev1",
    )
    assert fb.feedback_id
    records = store.load_all()
    assert len(records) == 1
    assert store.acceptance_rate() == 1.0


def test_feedback_reaction_mapping(tmp_path: Path):
    store = LearningStore(tmp_path / "reaction.jsonl")
    collector = FeedbackCollector(store=store)
    fb = collector.record_reaction(
        trace_id="t1",
        pr="org/repo#2",
        reaction="+1",
        reviewer="senior",
    )
    assert fb is not None
    assert fb.verdict == "accepted"


def test_decision_to_check_conclusion_mapping():
    from agents.review.formatter import decision_to_check_conclusion

    assert decision_to_check_conclusion(ReviewDecision.PASS) == "success"
    assert decision_to_check_conclusion(ReviewDecision.BLOCK) == "failure"
    assert decision_to_check_conclusion(ReviewDecision.ESCALATE) == "neutral"
