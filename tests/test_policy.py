"""Platform tests."""

from __future__ import annotations

from delivery_core.policy import PolicyEngine, PolicyInput, RiskTier


def test_policy_low_risk_small_doc_change():
    engine = PolicyEngine()
    decision = engine.classify(
        PolicyInput(
            event_type="review",
            files_changed=["docs/readme.md"],
            loc_added=10,
            loc_removed=2,
        )
    )
    assert decision.risk_tier == RiskTier.LOW
    assert not decision.require_senior_review


def test_policy_high_risk_auth_large_change():
    engine = PolicyEngine()
    decision = engine.classify(
        PolicyInput(
            event_type="review",
            files_changed=["src/auth/login.py", "src/auth/session.py"],
            loc_added=600,
            loc_removed=50,
            static_analysis_blockers=1,
        )
    )
    assert decision.risk_tier == RiskTier.HIGH
    assert decision.require_senior_review
    assert decision.block_merge_on_blockers


def test_policy_medium_business_logic():
    engine = PolicyEngine()
    decision = engine.classify(
        PolicyInput(
            event_type="review",
            files_changed=["src/inventory/invoice.py"],
            loc_added=120,
            loc_removed=30,
        )
    )
    assert decision.risk_tier == RiskTier.MEDIUM
