"""Active Review Agent — architecture and correctness via RAG."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from agents.review.models import ReviewFinding, Severity
from delivery_core.retriever import InMemoryRetriever, format_context
from routing.router import ModelRouter, RouterConfig

GenerateFn = Callable[[str, str], str]


class Retriever(Protocol):
    def invoke(self, query: str, *, k: int = 8) -> list[Any]: ...


@dataclass
class ActiveReviewResult:
    agent: str = "active_review"
    findings: list[ReviewFinding] = field(default_factory=list)
    rag_notes: str = ""
    sources: list[str] = field(default_factory=list)
    model: str = ""

    def to_dict(self) -> dict:
        return {
            "agent": self.agent,
            "findings": [f.to_dict() for f in self.findings],
            "rag_notes": self.rag_notes,
            "sources": self.sources,
            "model": self.model,
        }


class ActiveReviewAgent:
    """Reviews correctness, maintainability, and architecture compliance."""

    def __init__(
        self,
        *,
        retriever: Retriever | None = None,
        generate: GenerateFn | None = None,
        router: ModelRouter | None = None,
    ) -> None:
        self.retriever = retriever or InMemoryRetriever([])
        self.generate = generate or (lambda _p, _m: "")
        self.router = router or ModelRouter(RouterConfig())

    def analyze(
        self,
        *,
        pr_title: str,
        files_changed: list[str],
        loc_changed: int = 0,
        risk_tier: str = "low",
    ) -> ActiveReviewResult:
        query = (
            f"Review PR: {pr_title}. Files: {', '.join(files_changed[:10])}. "
            "Check architecture ADRs and coding standards."
        )
        decision = self.router.route(query, loc_changed=loc_changed, risk_tier=risk_tier)
        docs = self.retriever.invoke(query, k=8)
        context, sources = format_context(docs)

        findings: list[ReviewFinding] = []
        rag_notes = ""

        if context:
            rag_notes = f"Relevant standards:\n{context[:2000]}"
            if any(kw in context.lower() for kw in ("oauth", "jwt", "authentication")):
                if any("auth" in f for f in files_changed):
                    findings.append(
                        ReviewFinding(
                            severity=Severity.WARNING,
                            dimension="architecture",
                            message="Auth changes should follow ADR authentication guidelines",
                        )
                    )
            if "pytest" in context.lower() or "unit test" in context.lower():
                if not any("test" in f.lower() for f in files_changed):
                    findings.append(
                        ReviewFinding(
                            severity=Severity.SUGGESTION,
                            dimension="maintainability",
                            message="Coding standards require tests for business logic changes",
                        )
                    )

        if self.generate and context:
            prompt = (
                f"List any architecture or correctness concerns for this PR.\n"
                f"PR: {pr_title}\nFiles: {files_changed}\n\nContext:\n{context}\n\nConcerns:"
            )
            llm_output = self.generate(prompt, decision.model)
            if llm_output and "no concerns" not in llm_output.lower()[:50]:
                rag_notes = f"{rag_notes}\n\n{llm_output[:1500]}".strip()

        return ActiveReviewResult(
            findings=findings,
            rag_notes=rag_notes,
            sources=sources,
            model=decision.model,
        )
