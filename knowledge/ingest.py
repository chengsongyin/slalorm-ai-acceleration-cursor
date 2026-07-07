from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.documents import Document

from knowledge.chunking import chunk_documents
from knowledge.loaders import load_file
from knowledge.qdrant_store import (
    content_hash,
    load_file_state,
    save_file_state,
    upsert_documents,
)

SUPPORTED_SUFFIXES = {".md", ".txt", ".html", ".htm", ".pdf", ".yaml", ".yml"}


def discover_files(data_dir: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(data_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
            files.append(path)
    return files


def file_fingerprint(path: Path) -> str:
    stat = path.stat()
    return hashlib.sha256(f"{path}:{stat.st_mtime_ns}:{stat.st_size}".encode()).hexdigest()


def ingest_directory(
    data_dir: Path,
    *,
    recreate: bool = False,
    project_root: Path | None = None,
) -> int:
    data_dir = data_dir.resolve()
    root = (project_root or Path.cwd()).resolve()
    if not data_dir.exists():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    state = {} if recreate else load_file_state(data_dir)
    all_chunks: list[Document] = []
    new_state: dict[str, str] = {}

    for file_path in discover_files(data_dir):
        fingerprint = file_fingerprint(file_path)
        rel = str(file_path.resolve().relative_to(root))
        new_state[rel] = fingerprint
        if not recreate and state.get(rel) == fingerprint:
            continue

        meta, text = load_file(data_dir, file_path, project_root=root)
        if not text:
            continue
        chunks = chunk_documents(text, meta)
        for chunk in chunks:
            chunk.metadata["content_hash"] = content_hash(chunk.page_content, meta.source_path)
        all_chunks.extend(chunks)

    count = upsert_documents(all_chunks, recreate=recreate)
    save_file_state(data_dir, new_state)
    return count


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Ingest delivery knowledge into Qdrant")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--recreate", action="store_true", help="Drop and rebuild collection")
    args = parser.parse_args()

    count = ingest_directory(args.data_dir, recreate=args.recreate)
    print(f"Ingested {count} chunks into Qdrant collection.")


if __name__ == "__main__":
    main()
