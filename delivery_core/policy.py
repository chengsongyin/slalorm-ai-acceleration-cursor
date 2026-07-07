"""Risk tier policy engine for delivery events."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class RiskTier(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


HIGH_RISK_PATHS = re.compile(
    r"(auth|security|payment|billing|credential|secret|infra|deploy|migration|"
    r"database|sql|pii|hipaa|pci)",
    re.IGNORECASE,
)

AUTH_PATHS = re.compile(r"(auth|login|session|token|oauth|jwt|permission|rbac)", re.IGNORECASE)


@dataclass
class PolicyInput:
    """Normalized input for policy classification."""

    event_type: str
    files_changed: list[str] = field(default_factory=list)
    loc_added: int = 0
    loc_removed: int = 0
    labels: list[str] = field(default_factory=list)
    has_tests_changed: bool = False
    static_analysis_blockers: int = 0


@dataclass
class PolicyDecision:
    risk_tier: RiskTier
    reasons: list[str] = field(default_factory=list)
    require_senior_review: bool = False
    block_merge_on_blockers: bool = False
    auto_commit_tests: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_tier": self.risk_tier.value,
            "reasons": self.reasons,
            "require_senior_review": self.require_senior_review,
            "block_merge_on_blockers": self.block_merge_on_blockers,
            "auto_commit_tests": self.auto_commit_tests,
        }


class PolicyEngine:
    """Classify delivery events into risk tiers controlling agent autonomy."""

    def __init__(
        self,
        *,
        low_loc_threshold: int = 50,
        medium_loc_threshold: int = 500,
    ) -> None:
        self.low_loc_threshold = low_loc_threshold
        self.medium_loc_threshold = medium_loc_threshold

    def classify(self, event: PolicyInput) -> PolicyDecision:
        reasons: list[str] = []
        score = 0

        total_loc = event.loc_added + event.loc_removed
        if total_loc < self.low_loc_threshold:
            reasons.append(f"small change ({total_loc} LOC)")
        elif total_loc <= self.medium_loc_threshold:
            score += 1
            reasons.append(f"medium change ({total_loc} LOC)")
        else:
            score += 2
            reasons.append(f"large change ({total_loc} LOC)")

        for path in event.files_changed:
            if HIGH_RISK_PATHS.search(path):
                score += 2
                reasons.append(f"high-risk path: {path}")
                break
            if AUTH_PATHS.search(path):
                score += 1
                reasons.append(f"auth-related path: {path}")
                break

        if event.static_analysis_blockers > 0:
            score += 2
            reasons.append(f"{event.static_analysis_blockers} static analysis blockers")

        if event.event_type == "incident" and "sev1" in [label.lower() for label in event.labels]:
            score += 2
            reasons.append("sev1 incident")

        if score >= 3:
            tier = RiskTier.HIGH
        elif score >= 1:
            tier = RiskTier.MEDIUM
        else:
            tier = RiskTier.LOW

        return PolicyDecision(
            risk_tier=tier,
            reasons=reasons,
            require_senior_review=tier == RiskTier.HIGH or event.static_analysis_blockers > 0,
            block_merge_on_blockers=tier != RiskTier.LOW and event.static_analysis_blockers > 0,
            auto_commit_tests=tier == RiskTier.LOW and not event.has_tests_changed,
        )


def classify_paths(paths: list[str | Path]) -> RiskTier:
    """Quick helper to classify a list of file paths."""
    engine = PolicyEngine()
    decision = engine.classify(
        PolicyInput(
            event_type="review",
            files_changed=[str(p) for p in paths],
        )
    )
    return decision.risk_tier
