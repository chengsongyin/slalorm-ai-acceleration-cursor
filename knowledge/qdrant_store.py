from __future__ import annotations

import hashlib
import os
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_ollama import OllamaEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams

DEFAULT_COLLECTION = "delivery_knowledge"
DEFAULT_EMBEDDING_DIM = 1024


class FakeEmbeddings(Embeddings):
    """Token-bucket embeddings for CI when Ollama is unavailable."""

    def __init__(self, dim: int = DEFAULT_EMBEDDING_DIM) -> None:
        self.dim = dim

    def _vectorize(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in text.lower().split():
            token = "".join(ch for ch in token if ch.isalnum())
            if not token:
                continue
            idx = int(hashlib.md5(token.encode()).hexdigest(), 16) % self.dim
            vec[idx] += 1.0
        norm = sum(value * value for value in vec) ** 0.5 or 1.0
        return [value / norm for value in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vectorize(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vectorize(text)


def get_embeddings() -> Embeddings:
    if os.getenv("CI_FAKE_EMBEDDINGS", "").lower() in {"1", "true", "yes"}:
        dim = int(os.getenv("EMBEDDING_DIMENSION", str(DEFAULT_EMBEDDING_DIM)))
        return FakeEmbeddings(dim=dim)
    return OllamaEmbeddings(
        model=os.getenv("EMBEDDING_MODEL", "qllama/bge-large-en-v1.5"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
    )


def get_client() -> QdrantClient:
    return QdrantClient(
        url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        check_compatibility=False,
    )


def ensure_collection(client: QdrantClient, collection: str, dim: int) -> None:
    if client.collection_exists(collection):
        return
    client.create_collection(
        collection_name=collection,
        vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
    )


def content_hash(text: str, source_path: str) -> str:
    payload = f"{source_path}:{text}".encode()
    return hashlib.sha256(payload).hexdigest()


def build_vector_store(
    client: QdrantClient | None = None,
    collection: str | None = None,
) -> QdrantVectorStore:
    client = client or get_client()
    collection = collection or os.getenv("QDRANT_COLLECTION", DEFAULT_COLLECTION)
    dim = int(os.getenv("EMBEDDING_DIMENSION", str(DEFAULT_EMBEDDING_DIM)))
    ensure_collection(client, collection, dim)
    return QdrantVectorStore(
        client=client,
        collection_name=collection,
        embedding=get_embeddings(),
    )


def upsert_documents(
    documents: list[Document],
    *,
    recreate: bool = False,
    collection: str | None = None,
) -> int:
    client = get_client()
    collection = collection or os.getenv("QDRANT_COLLECTION", DEFAULT_COLLECTION)
    dim = int(os.getenv("EMBEDDING_DIMENSION", str(DEFAULT_EMBEDDING_DIM)))

    if recreate:
        if client.collection_exists(collection):
            client.delete_collection(collection)
        ensure_collection(client, collection, dim)
    else:
        ensure_collection(client, collection, dim)

    if not documents:
        return 0

    store = build_vector_store(client=client, collection=collection)
    store.add_documents(documents)
    return len(documents)


def file_state_path(data_dir: Path) -> Path:
    return data_dir / ".ingest_state.json"


def load_file_state(data_dir: Path) -> dict[str, str]:
    path = file_state_path(data_dir)
    if not path.exists():
        return {}
    import json

    return json.loads(path.read_text())


def save_file_state(data_dir: Path, state: dict[str, str]) -> None:
    import json

    path = file_state_path(data_dir)
    path.write_text(json.dumps(state, indent=2, sort_keys=True))
