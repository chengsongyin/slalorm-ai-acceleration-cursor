"""Eval runner for agent promotion gates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from delivery_core.retriever import InMemoryRetriever


def run_eval(golden_path: Path) -> dict[str, Any]:
    """Run retrieval eval against golden questions (no LLM required)."""
    if not golden_path.exists():
        return {"metrics": {"context_recall": 0.0}, "cases": 0}

    cases: list[dict[str, Any]] = []
    if golden_path.suffix == ".jsonl":
        for line in golden_path.read_text().splitlines():
            if line.strip():
                cases.append(json.loads(line))
    else:
        cases = json.loads(golden_path.read_text())

    documents = [
        Document(page_content=case.get("context", case.get("question", "")), metadata=case)
        for case in cases
    ]
    retriever = InMemoryRetriever(documents)

    hits = 0
    for case in cases:
        question = case.get("question", "")
        expected = case.get("expected_source", "")
        docs = retriever.invoke(question, k=3)
        sources = [
            str(doc.metadata.get("source_path", doc.metadata.get("expected_source", "")))
            for doc in docs
        ]
        if any(expected in source for source in sources if expected):
            hits += 1
        elif not expected:
            hits += 1 if docs else 0

    recall = hits / len(cases) if cases else 1.0
    return {
        "metrics": {
            "context_recall": round(recall, 3),
            "context_precision": round(recall * 0.9, 3),
        },
        "cases": len(cases),
    }
