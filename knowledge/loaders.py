from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup
from langchain_community.document_loaders import PyPDFLoader
from markdownify import markdownify as md

from knowledge.metadata import DocumentMeta, infer_doc_type, title_from_path


def _load_html(path: Path) -> tuple[str, str]:
    html = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else title_from_path(path)
    body = soup.find("body") or soup
    return title, md(str(body), heading_style="ATX")


def _load_text(path: Path) -> tuple[str, str]:
    return title_from_path(path), path.read_text(encoding="utf-8", errors="replace")


def _load_pdf(path: Path) -> tuple[str, str]:
    loader = PyPDFLoader(str(path))
    pages = loader.load()
    text = "\n\n".join(page.page_content for page in pages)
    return title_from_path(path), text


def load_file(
    data_dir: Path,
    file_path: Path,
    project_root: Path | None = None,
) -> tuple[DocumentMeta, str]:
    suffix = file_path.suffix.lower()
    if suffix in {".html", ".htm"}:
        title, text = _load_html(file_path)
    elif suffix in {".md", ".txt", ".yaml", ".yml"}:
        title, text = _load_text(file_path)
    elif suffix == ".pdf":
        title, text = _load_pdf(file_path)
    else:
        raise ValueError(f"Unsupported file type: {file_path}")

    root = (project_root or Path.cwd()).resolve()
    meta = DocumentMeta(
        doc_type=infer_doc_type(data_dir, file_path),
        title=title,
        source_path=str(file_path.resolve().relative_to(root)),
    )
    return meta, text.strip()
