"""Shared knowledge retriever for delivery agents."""

from __future__ import annotations

from typing import Protocol

from langchain_core.documents import Document


class Retriever(Protocol):
    def invoke(self, query: str, *, k: int = 8) -> list[Document]: ...


class InMemoryRetriever:
    """Simple keyword retriever for tests and offline use."""

    def __init__(self, documents: list[Document]) -> None:
        self.documents = documents

    def invoke(self, query: str, *, k: int = 8) -> list[Document]:
        tokens = set(query.lower().split())
        scored: list[tuple[int, Document]] = []
        for doc in self.documents:
            content = doc.page_content.lower()
            score = sum(1 for token in tokens if token in content)
            if score:
                scored.append((score, doc))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [doc for _, doc in scored[:k]]


def build_retriever(*, top_k: int = 8) -> Retriever:
    """Wire retriever to Qdrant vector store."""
    from knowledge.qdrant_store import build_vector_store

    store = build_vector_store()
    retriever = store.as_retriever(search_kwargs={"k": top_k})

    class _Wrapper:
        def invoke(self, query: str, *, k: int = top_k) -> list[Document]:
            return retriever.invoke(query)

    return _Wrapper()


def format_context(docs: list[Document]) -> tuple[str, list[str]]:
    sources = [str(doc.metadata.get("source_path", "")) for doc in docs]
    context = "\n\n".join(doc.page_content for doc in docs)
    return context, [s for s in sources if s]
