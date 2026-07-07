"""Review Orchestrator — parallel fan-out to sub-agents."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Callable

from agents.review.aggregator import AggregatedReview, ResultAggregator
from agents.review.subagents.active_review import ActiveReviewAgent, ActiveReviewResult
from agents.review.subagents.diff_compare import DiffCompareAgent, DiffCompareResult
from agents.review.subagents.security import SecurityAgent, SecurityResult
from delivery_core.policy import PolicyEngine, PolicyInput

GenerateFn = Callable[[str, str], str]


@dataclass
class ReviewOrchestratorResult:
    aggregated: AggregatedReview
    risk_tier: str
    trace_id: str = ""
    sources: list[str] = field(default_factory=list)
    subagent_results: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "aggregated": self.aggregated.to_dict(),
            "risk_tier": self.risk_tier,
            "trace_id": self.trace_id,
            "sources": self.sources,
            "subagent_results": self.subagent_results,
        }


class ReviewOrchestrator:
    """Runs DiffCompare, Security, and ActiveReview agents in parallel."""

    def __init__(
        self,
        *,
        diff_agent: DiffCompareAgent | None = None,
        security_agent: SecurityAgent | None = None,
        active_agent: ActiveReviewAgent | None = None,
        aggregator: ResultAggregator | None = None,
        policy: PolicyEngine | None = None,
        max_workers: int = 3,
    ) -> None:
        self.diff_agent = diff_agent or DiffCompareAgent()
        self.security_agent = security_agent or SecurityAgent()
        self.active_agent = active_agent or ActiveReviewAgent()
        self.aggregator = aggregator or ResultAggregator()
        self.policy = policy or PolicyEngine()
        self.max_workers = max_workers

    def run(
        self,
        files: list[dict],
        *,
        pr_title: str = "",
        sarif: dict[str, Any] | None = None,
    ) -> ReviewOrchestratorResult:
        trace_id = uuid.uuid4().hex[:12]

        diff_result: DiffCompareResult | None = None
        security_result: SecurityResult | None = None
        active_result: ActiveReviewResult | None = None

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(self.diff_agent.analyze, files): "diff",
                executor.submit(self.security_agent.analyze, files, sarif=sarif): "security",
            }
            for future in as_completed(futures):
                name = futures[future]
                if name == "diff":
                    diff_result = future.result()
                else:
                    security_result = future.result()

        assert diff_result is not None
        assert security_result is not None

        policy_input = PolicyInput(
            event_type="review",
            files_changed=diff_result.files_changed,
            loc_added=diff_result.loc_added,
            loc_removed=diff_result.loc_removed,
            has_tests_changed=diff_result.has_test_changes,
            static_analysis_blockers=security_result.blocker_count,
        )
        policy_decision = self.policy.classify(policy_input)
        risk_tier = policy_decision.risk_tier.value

        active_result = self.active_agent.analyze(
            pr_title=pr_title,
            files_changed=diff_result.files_changed,
            loc_changed=diff_result.loc_added + diff_result.loc_removed,
            risk_tier=risk_tier,
        )

        aggregated = self.aggregator.aggregate(
            diff_result,
            security_result,
            active_result,
            risk_tier=risk_tier,
        )

        return ReviewOrchestratorResult(
            aggregated=aggregated,
            risk_tier=risk_tier,
            trace_id=trace_id,
            sources=active_result.sources,
            subagent_results={
                "diff_compare": diff_result.to_dict(),
                "security": security_result.to_dict(),
                "active_review": active_result.to_dict(),
            },
        )
