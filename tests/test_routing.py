"""Router tests."""

from __future__ import annotations

from routing.router import FAST, HEAVY, ModelRouter, RouterConfig


def test_route_simple_query_to_fast():
    router = ModelRouter(RouterConfig())
    decision = router.route("list all services")
    assert decision.tier == FAST


def test_route_security_diff_to_heavy():
    router = ModelRouter(RouterConfig())
    decision = router.route(
        "review security auth changes",
        loc_changed=300,
        risk_tier="high",
    )
    assert decision.tier == HEAVY
    assert decision.score >= 3
