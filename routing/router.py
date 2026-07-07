"""Heuristic model router for delivery agents."""

from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass, field

from dotenv import load_dotenv

FAST = "fast"
HEAVY = "heavy"

_HEAVY_PATTERNS: tuple[tuple[str, int], ...] = (
    (r"\bsecurity\b|\bauth\b|\binjection\b|\bsecret\b", 3),
    (r"\broot\s+cause\b|\bincident\b|\boutage\b", 3),
    (r"\brefactor\b|\barchitect(?:ure)?\b", 2),
    (r"\bgenerate\b|\bimplement\b|\btest\s+case\b", 2),
    (r"\bcompare\b|\btrade[\s-]?offs?\b", 2),
    (r"\bdebug\b|\btroubleshoot\b", 3),
)

_FAST_PATTERNS: tuple[tuple[str, int], ...] = (
    (r"\blist\b|\bsummarize\b|\bstatus\b", 1),
    (r"^\s*(?:what|who|when|where)\s+(?:is|are)\b", 2),
)

_CODE_FENCE = re.compile(r"```|\bdef\s+\w+\(|\bclass\s+\w+\b", re.MULTILINE)


@dataclass
class RouterConfig:
    fast_model: str = "qwen3:8b"
    heavy_model: str = "qwen3:14b"
    complexity_threshold: int = 3
    long_query_words: int = 80
    loc_heavy_threshold: int = 200

    @classmethod
    def from_env(cls) -> "RouterConfig":
        heavy_default = os.getenv("LLM_MODEL", "qwen3:14b")
        return cls(
            fast_model=os.getenv("ROUTER_FAST_MODEL", "qwen3:8b"),
            heavy_model=os.getenv("ROUTER_HEAVY_MODEL", heavy_default),
            complexity_threshold=int(os.getenv("ROUTER_COMPLEXITY_THRESHOLD", "3")),
            long_query_words=int(os.getenv("ROUTER_LONG_QUERY_WORDS", "80")),
            loc_heavy_threshold=int(os.getenv("ROUTER_LOC_HEAVY_THRESHOLD", "200")),
        )


@dataclass
class RouteDecision:
    tier: str
    model: str
    score: int
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "tier": self.tier,
            "model": self.model,
            "score": self.score,
            "reasons": self.reasons,
        }


class ModelRouter:
    """Picks a model tier using deterministic heuristics."""

    def __init__(self, config: RouterConfig | None = None) -> None:
        self.config = config or RouterConfig()

    def score(
        self, query: str, *, loc_changed: int = 0, risk_tier: str = "low"
    ) -> tuple[int, list[str]]:
        text = query.strip()
        lowered = text.lower()
        score = 0
        reasons: list[str] = []

        for pattern, weight in _HEAVY_PATTERNS:
            if re.search(pattern, lowered):
                score += weight
                reasons.append(f"+{weight} heavy-signal: /{pattern}/")

        for pattern, weight in _FAST_PATTERNS:
            if re.search(pattern, lowered):
                score -= weight
                reasons.append(f"-{weight} fast-signal: /{pattern}/")

        if loc_changed >= self.config.loc_heavy_threshold:
            score += 3
            reasons.append(f"+3 large diff ({loc_changed} LOC)")

        if risk_tier == "high":
            score += 4
            reasons.append("+4 high risk tier")
        elif risk_tier == "medium":
            score += 2
            reasons.append("+2 medium risk tier")

        word_count = len(text.split())
        if word_count >= self.config.long_query_words:
            score += 2
            reasons.append(f"+2 long query ({word_count} words)")

        if _CODE_FENCE.search(text):
            score += 2
            reasons.append("+2 contains code")

        return score, reasons

    def route(
        self,
        query: str,
        *,
        force_tier: str | None = None,
        loc_changed: int = 0,
        risk_tier: str = "low",
    ) -> RouteDecision:
        if force_tier in (FAST, HEAVY):
            model = self.config.fast_model if force_tier == FAST else self.config.heavy_model
            return RouteDecision(force_tier, model, 0, [f"forced tier: {force_tier}"])

        score, reasons = self.score(query, loc_changed=loc_changed, risk_tier=risk_tier)
        if score >= self.config.complexity_threshold:
            return RouteDecision(HEAVY, self.config.heavy_model, score, reasons)
        return RouteDecision(FAST, self.config.fast_model, score, reasons)


def route(
    query: str,
    *,
    config: RouterConfig | None = None,
    force_tier: str | None = None,
    loc_changed: int = 0,
    risk_tier: str = "low",
) -> RouteDecision:
    return ModelRouter(config).route(
        query, force_tier=force_tier, loc_changed=loc_changed, risk_tier=risk_tier
    )


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Route a query to a model tier")
    parser.add_argument("query", help="The user query to route")
    parser.add_argument("--force-tier", choices=[FAST, HEAVY], default=None)
    parser.add_argument("--loc-changed", type=int, default=0)
    parser.add_argument("--risk-tier", choices=["low", "medium", "high"], default="low")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    decision = route(
        args.query,
        config=RouterConfig.from_env(),
        force_tier=args.force_tier,
        loc_changed=args.loc_changed,
        risk_tier=args.risk_tier,
    )
    if args.json:
        print(json.dumps(decision.to_dict(), indent=2))
    else:
        print(f"tier={decision.tier} model={decision.model} score={decision.score}")


if __name__ == "__main__":
    main()
