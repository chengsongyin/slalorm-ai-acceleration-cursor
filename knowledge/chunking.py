from __future__ import annotations

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from knowledge.metadata import DocumentMeta

DEFAULT_CHUNK_SIZE = 768
DEFAULT_CHUNK_OVERLAP = 96
HEADERS = [("#", "h1"), ("##", "h2"), ("###", "h3")]


def chunk_documents(text: str, meta: DocumentMeta) -> list[Document]:
    header_splitter = MarkdownHeaderTextSplitter(headers_to_split_on=HEADERS)
    try:
        sections = header_splitter.split_text(text)
    except Exception:
        sections = [Document(page_content=text, metadata={})]

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=DEFAULT_CHUNK_SIZE,
        chunk_overlap=DEFAULT_CHUNK_OVERLAP,
    )

    chunks: list[Document] = []
    for section in sections:
        section_meta = {**section.metadata}
        section_label = " > ".join(
            str(section_meta[k]) for k in ("h1", "h2", "h3") if k in section_meta
        )
        for piece in text_splitter.split_documents([section]):
            header_prefix = f"[{section_label}]\n" if section_label else ""
            chunks.append(
                Document(
                    page_content=f"{header_prefix}{piece.page_content}".strip(),
                    metadata={
                        "doc_type": meta.doc_type,
                        "title": meta.title,
                        "source_path": meta.source_path,
                        "section": section_label,
                        "ingested_at": meta.ingested_at,
                    },
                )
            )
    return chunks
