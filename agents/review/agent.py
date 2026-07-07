"""Review agent — AI-first PR analysis via multi-agent orchestrator."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from typing import Any, Callable

from agents.review.aggregator import ReviewDecision
from agents.review.diff_analyzer import DiffAnalysis
from agents.review.feedback import FeedbackCollector
from agents.review.formatter import (
    check_summary_from_aggregated,
    decision_to_check_conclusion,
    format_review_comment,
)
from agents.review.orchestrator import ReviewOrchestrator
from agents.review.subagents.active_review import ActiveReviewAgent
from delivery_core.retriever import InMemoryRetriever
from routing.router import ModelRouter, RouterConfig


@dataclass
class ReviewResult:
    decision: str
    aggregated: dict[str, Any]
    analysis: DiffAnalysis
    risk_tier: str
    comment: str
    check_conclusion: str
    check_summary: str
    trace_id: str = ""
    confidence: float = 0.0
    sources: list[str] = field(default_factory=list)
    subagent_results: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "aggregated": self.aggregated,
            "analysis": self.analysis.to_dict(),
            "risk_tier": self.risk_tier,
            "comment": self.comment,
            "check_conclusion": self.check_conclusion,
            "check_summary": self.check_summary,
            "trace_id": self.trace_id,
            "confidence": self.confidence,
            "sources": self.sources,
            "subagent_results": self.subagent_results,
        }


class ReviewAgent:
    """Thin facade over ReviewOrchestrator."""

    def __init__(
        self,
        orchestrator: ReviewOrchestrator | None = None,
        *,
        generate: Callable[[str, str], str] | None = None,
        feedback: FeedbackCollector | None = None,
    ) -> None:
        if orchestrator is not None:
            self.orchestrator = orchestrator
        else:
            retriever = InMemoryRetriever([])
            active = ActiveReviewAgent(
                retriever=retriever,
                generate=generate or (lambda _p, _m: ""),
                router=ModelRouter(RouterConfig()),
            )
            self.orchestrator = ReviewOrchestrator(active_agent=active)
        self.feedback = feedback or FeedbackCollector()

    def review_pr(
        self,
        files: list[dict],
        *,
        pr_title: str = "",
        pr_ref: str = "",
        sarif: dict | None = None,
    ) -> ReviewResult:
        run = self.orchestrator.run(files, pr_title=pr_title, sarif=sarif)
        aggregated = run.aggregated
        diff = aggregated.diff_compare

        analysis = DiffAnalysis(
            files=diff.files if diff else [],
            findings=aggregated.findings,
            loc_added=diff.loc_added if diff else 0,
            loc_removed=diff.loc_removed if diff else 0,
            files_changed=diff.files_changed if diff else [],
            has_test_changes=diff.has_test_changes if diff else False,
            blocker_count=aggregated.blocker_count,
        )

        rag_notes = ""
        if aggregated.active_review:
            rag_notes = aggregated.active_review.rag_notes

        comment = format_review_comment(
            aggregated,
            risk_tier=run.risk_tier,
            trace_id=run.trace_id,
            rag_notes=rag_notes,
        )
        conclusion = decision_to_check_conclusion(aggregated.decision)
        confidence = aggregated.score if aggregated.decision != ReviewDecision.BLOCK else 0.0

        return ReviewResult(
            decision=aggregated.decision.value,
            aggregated=aggregated.to_dict(),
            analysis=analysis,
            risk_tier=run.risk_tier,
            comment=comment,
            check_conclusion=conclusion,
            check_summary=check_summary_from_aggregated(aggregated),
            trace_id=run.trace_id,
            confidence=confidence,
            sources=run.sources,
            subagent_results=run.subagent_results,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run review agent on a diff JSON file")
    parser.add_argument("diff_file", help="JSON file with GitHub-style files array")
    parser.add_argument("--title", default="")
    args = parser.parse_args()

    files = json.loads(open(args.diff_file).read())
    agent = ReviewAgent()
    result = agent.review_pr(files, pr_title=args.title)
    print(json.dumps(result.to_dict(), indent=2))


if __name__ == "__main__":
    main()
