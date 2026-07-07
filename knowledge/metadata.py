from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class DocumentMeta:
    doc_type: str
    title: str
    source_path: str
    ingested_at: str = ""

    def __post_init__(self) -> None:
        if not self.ingested_at:
            self.ingested_at = datetime.now(timezone.utc).isoformat()


DOC_TYPE_MAP = {
    "adrs": "adr",
    "architecture": "architecture",
    "runbooks": "runbook",
    "coding_standards": "coding_standard",
    "postmortems": "postmortem",
    "codeowners": "ownership",
    "service_catalog": "service_catalog",
}


def infer_doc_type(data_dir: Path, file_path: Path) -> str:
    try:
        rel = file_path.resolve().relative_to(data_dir.resolve())
        top = rel.parts[0] if rel.parts else ""
        return DOC_TYPE_MAP.get(top, "general")
    except ValueError:
        return "general"


def title_from_path(path: Path) -> str:
    return path.stem.replace("-", " ").replace("_", " ").title()
