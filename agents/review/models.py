"""Shared review data types."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    BLOCKER = "blocker"
    WARNING = "warning"
    SUGGESTION = "suggestion"


@dataclass
class DiffFile:
    path: str
    patch: str
    status: str = "modified"
    additions: int = 0
    deletions: int = 0


@dataclass
class ReviewFinding:
    severity: Severity
    dimension: str
    message: str
    file: str = ""
    line: int | None = None

    def to_dict(self) -> dict:
        return {
            "severity": self.severity.value,
            "dimension": self.dimension,
            "message": self.message,
            "file": self.file,
            "line": self.line,
        }


@dataclass
class DiffAnalysis:
    files: list[DiffFile] = field(default_factory=list)
    findings: list[ReviewFinding] = field(default_factory=list)
    loc_added: int = 0
    loc_removed: int = 0
    files_changed: list[str] = field(default_factory=list)
    has_test_changes: bool = False
    blocker_count: int = 0

    def to_dict(self) -> dict:
        return {
            "files": [f.path for f in self.files],
            "findings": [f.to_dict() for f in self.findings],
            "loc_added": self.loc_added,
            "loc_removed": self.loc_removed,
            "has_test_changes": self.has_test_changes,
            "blocker_count": self.blocker_count,
        }


def parse_patch_files(files: list[dict]) -> list[DiffFile]:
    """Parse GitHub-style file dicts into DiffFile objects."""
    result: list[DiffFile] = []
    for item in files:
        patch = item.get("patch", "") or ""
        additions = patch.count("\n+") - patch.count("\n+++")
        deletions = patch.count("\n-") - patch.count("\n---")
        result.append(
            DiffFile(
                path=item.get("filename", ""),
                patch=patch,
                status=item.get("status", "modified"),
                additions=max(additions, 0),
                deletions=max(deletions, 0),
            )
        )
    return result
