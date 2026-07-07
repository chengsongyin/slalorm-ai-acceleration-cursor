"""
Delivery agent orchestrator.

Runs the shared agentic loop:

    policy -> route -> retrieve -> act -> trace

All collaborators are injectable for unit testing without Qdrant or Ollama.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from delivery_core.policy import PolicyDecision, PolicyEngine, PolicyInput
from delivery_core.retriever import format_context
from mlops.tracing import Tracer
from routing.router import ModelRouter, RouterConfig

GenerateFn = Callable[[str, str], str]
ActFn = Callable[[str, str, str, PolicyDecision], Any]


class Retriever(Protocol):
    def invoke(self, query: str, *, k: int = 8) -> list[Any]: ...


@dataclass
class AgentRunResult:
    agent: str
    event: str
    output: Any
    model: str
    tier: str
    risk_tier: str
    sources: list[str] = field(default_factory=list)
    trace_id: str = ""
    duration_ms: float = 0.0
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent": self.agent,
            "event": self.event,
            "output": self.output,
            "model": self.model,
            "tier": self.tier,
            "risk_tier": self.risk_tier,
            "sources": self.sources,
            "trace_id": self.trace_id,
            "duration_ms": self.duration_ms,
            "confidence": self.confidence,
        }


class DeliveryOrchestrator:
    """Shared orchestration for review, test, and incident agents."""

    def __init__(
        self,
        *,
        agent: str,
        retriever: Retriever,
        generate: GenerateFn,
        act: ActFn | None = None,
        router: ModelRouter | None = None,
        policy: PolicyEngine | None = None,
        top_k: int = 8,
        trace_sink: Any = "default",
    ) -> None:
        self.agent = agent
        self.retriever = retriever
        self.generate = generate
        self.act = act
        self.router = router or ModelRouter(RouterConfig.from_env())
        self.policy = policy or PolicyEngine()
        self.top_k = top_k
        self.trace_sink = trace_sink

    def run(
        self,
        event: str,
        query: str,
        *,
        policy_input: PolicyInput | None = None,
        loc_changed: int = 0,
    ) -> AgentRunResult:
        if self.trace_sink == "default":
            tracer = Tracer(self.agent, event)
        else:
            tracer = Tracer(self.agent, event, sink=self.trace_sink)

        policy_input = policy_input or PolicyInput(event_type=self.agent)
        with tracer.span("policy") as span:
            policy_decision = self.policy.classify(policy_input)
            span.metadata.update(policy_decision.to_dict())

        with tracer.span("route") as span:
            decision = self.router.route(
                query,
                loc_changed=loc_changed,
                risk_tier=policy_decision.risk_tier.value,
            )
            span.metadata.update(decision.to_dict())

        with tracer.span("retrieve", top_k=self.top_k) as span:
            docs = self.retriever.invoke(query, k=self.top_k)
            context, sources = format_context(docs)
            span.metadata["retrieved"] = len(docs)
            span.metadata["sources"] = sources

        with tracer.span("act", model=decision.model) as span:
            if self.act is not None:
                output = self.act(query, context, decision.model, policy_decision)
            else:
                prompt = (
                    f"Answer using only the context.\n\n"
                    f"Question: {query}\n\nContext:\n{context}\n\nAnswer:"
                )
                output = self.generate(prompt, decision.model)
            span.metadata["output_type"] = type(output).__name__

        confidence = getattr(output, "confidence", 0.0) if hasattr(output, "confidence") else 0.0
        trace = tracer.finish(
            output=json.dumps(output) if not isinstance(output, str) else output,
            model=decision.model,
            tier=decision.tier,
            risk_tier=policy_decision.risk_tier.value,
            confidence=float(confidence),
        )
        return AgentRunResult(
            agent=self.agent,
            event=event,
            output=output,
            model=decision.model,
            tier=decision.tier,
            risk_tier=policy_decision.risk_tier.value,
            sources=sources,
            trace_id=trace.trace_id,
            duration_ms=trace.duration_ms,
            confidence=float(confidence),
        )


def build_default_orchestrator(agent: str = "review", *, top_k: int = 8) -> DeliveryOrchestrator:
    from langchain_ollama import ChatOllama

    from delivery_core.retriever import build_retriever

    retriever = build_retriever(top_k=top_k)
    llm_cache: dict[str, ChatOllama] = {}

    def generate(prompt: str, model: str) -> str:
        if model not in llm_cache:
            llm_cache[model] = ChatOllama(model=model)
        response = llm_cache[model].invoke(prompt)
        return getattr(response, "content", str(response))

    return DeliveryOrchestrator(agent=agent, retriever=retriever, generate=generate, top_k=top_k)


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    parser = argparse.ArgumentParser(description="Run a delivery agent query")
    parser.add_argument("query", help="The question or event context")
    parser.add_argument("--agent", default="review", choices=["review", "test", "incident"])
    parser.add_argument("--top-k", type=int, default=8)
    args = parser.parse_args()

    orchestrator = build_default_orchestrator(agent=args.agent, top_k=args.top_k)
    result = orchestrator.run(args.agent, args.query)
    print(json.dumps(result.to_dict(), indent=2, default=str))


if __name__ == "__main__":
    main()
