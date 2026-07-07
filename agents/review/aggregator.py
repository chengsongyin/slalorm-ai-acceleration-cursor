"""Result Aggregator — combines sub-agent outputs into a review decision."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from agents.review.models import ReviewFinding, Severity
from agents.review.subagents.active_review import ActiveReviewResult
from agents.review.subagents.diff_compare import DiffCompareResult
from agents.review.subagents.security import SecurityResult


class ReviewDecision(str, Enum):
    PASS = "pass"
    BLOCK = "block"
    ESCALATE = "escalate"


@dataclass
class AggregatedReview:
    decision: ReviewDecision
    findings: list[ReviewFinding] = field(default_factory=list)
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)
    security_gate_triggered: bool = False
    diff_compare: DiffCompareResult | None = None
    security: SecurityResult | None = None
    active_review: ActiveReviewResult | None = None

    @property
    def blocker_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.BLOCKER)

    def to_dict(self) -> dict:
        return {
            "decision": self.decision.value,
            "findings": [f.to_dict() for f in self.findings],
            "score": self.score,
            "reasons": self.reasons,
            "security_gate_triggered": self.security_gate_triggered,
            "blocker_count": self.blocker_count,
        }


class ResultAggregator:
    """Weighted aggregation with security gate veto."""

    SECURITY_WARNING_WEIGHT = 0.3
    DIFF_WARNING_WEIGHT = 0.2
    ACTIVE_WEIGHT = 0.5
    PASS_THRESHOLD = 0.4

    def aggregate(
        self,
        diff_result: DiffCompareResult,
        security_result: SecurityResult,
        active_result: ActiveReviewResult,
        *,
        risk_tier: str = "low",
    ) -> AggregatedReview:
        all_findings = diff_result.findings + security_result.findings + active_result.findings
        reasons: list[str] = []
        score = 1.0

        if security_result.gate_triggered:
            reasons.append("security gate: blocker finding(s) detected")
            return AggregatedReview(
                decision=ReviewDecision.BLOCK,
                findings=all_findings,
                score=0.0,
                reasons=reasons,
                security_gate_triggered=True,
                diff_compare=diff_result,
                security=security_result,
                active_review=active_result,
            )

        for finding in security_result.findings:
            if finding.severity == Severity.WARNING:
                score -= self.SECURITY_WARNING_WEIGHT * 0.1
        for finding in diff_result.findings:
            if finding.severity in {Severity.WARNING, Severity.SUGGESTION}:
                score -= self.DIFF_WARNING_WEIGHT * 0.1
        for finding in active_result.findings:
            if finding.severity == Severity.WARNING:
                score -= self.ACTIVE_WEIGHT * 0.1
            elif finding.severity == Severity.SUGGESTION:
                score -= self.ACTIVE_WEIGHT * 0.05

        score = max(0.0, min(1.0, score))

        if risk_tier == "high":
            reasons.append("high risk tier — escalate to senior reviewer")
            decision = ReviewDecision.ESCALATE
        elif score >= self.PASS_THRESHOLD and not security_result.blocker_count:
            if risk_tier == "medium" and any(f.severity == Severity.WARNING for f in all_findings):
                reasons.append("medium risk with warnings — escalate")
                decision = ReviewDecision.ESCALATE
            else:
                reasons.append(f"score {score:.2f} >= threshold {self.PASS_THRESHOLD}")
                decision = ReviewDecision.PASS
        elif security_result.blocker_count > 0:
            reasons.append("security blockers present")
            decision = ReviewDecision.BLOCK
        else:
            reasons.append(f"score {score:.2f} below threshold or warnings require review")
            decision = ReviewDecision.ESCALATE

        return AggregatedReview(
            decision=decision,
            findings=all_findings,
            score=score,
            reasons=reasons,
            security_gate_triggered=security_result.gate_triggered,
            diff_compare=diff_result,
            security=security_result,
            active_review=active_result,
        )
