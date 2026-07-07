"""Orchestrator and tracing tests."""

from __future__ import annotations

from langchain_core.documents import Document

from delivery_core.orchestrator import DeliveryOrchestrator
from delivery_core.policy import PolicyInput
from delivery_core.retriever import InMemoryRetriever
from mlops.tracing import Tracer


def test_tracer_records_spans(tmp_path):
    sink = tmp_path / "traces.jsonl"
    tracer = Tracer("review", "test_event", sink=sink)
    with tracer.span("step1", key="value"):
        pass
    trace = tracer.finish(output="done", model="test", tier="fast", risk_tier="low")
    assert trace.trace_id
    assert len(trace.spans) == 1
    assert sink.exists()


def test_orchestrator_run_with_in_memory_retriever():
    docs = [
        Document(
            page_content="Use OAuth 2.0 JWT for API authentication.",
            metadata={"source_path": "data/adrs/0001-api-authentication.md"},
        )
    ]
    orchestrator = DeliveryOrchestrator(
        agent="review",
        retriever=InMemoryRetriever(docs),
        generate=lambda prompt, model: "Use JWT auth per ADR 0001",
        trace_sink=None,
    )
    result = orchestrator.run(
        "pr_review",
        "Review auth changes in API handler",
        policy_input=PolicyInput(
            event_type="review",
            files_changed=["src/auth/handler.py"],
            loc_added=30,
        ),
    )
    assert result.trace_id
    assert result.agent == "review"
    assert result.sources
