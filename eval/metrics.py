"""Eval metrics and thresholds for agent promotion gates."""

from __future__ import annotations

THRESHOLDS: dict[str, float] = {
    "context_recall": 0.70,
    "context_precision": 0.60,
    "faithfulness": 0.75,
    "review_acceptance_rate": 0.75,
    "coverage_improvement_rate": 0.60,
    "incident_owner_accuracy": 0.80,
}
