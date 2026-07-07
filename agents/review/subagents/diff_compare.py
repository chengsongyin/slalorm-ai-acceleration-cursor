"""Diff Compare Agent — change scope analysis."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from agents.review.models import DiffFile, ReviewFinding, Severity, parse_patch_files

_TEST_PATH = re.compile(
    r"(^|/)(test|tests|__tests__|spec)/|_test\.|\.test\.|\.spec\.", re.IGNORECASE
)


@dataclass
class DiffCompareResult:
    agent: str = "diff_compare"
    files: list[DiffFile] = field(default_factory=list)
    findings: list[ReviewFinding] = field(default_factory=list)
    loc_added: int = 0
    loc_removed: int = 0
    files_changed: list[str] = field(default_factory=list)
    has_test_changes: bool = False

    def to_dict(self) -> dict:
        return {
            "agent": self.agent,
            "findings": [f.to_dict() for f in self.findings],
            "loc_added": self.loc_added,
            "loc_removed": self.loc_removed,
            "files_changed": self.files_changed,
            "has_test_changes": self.has_test_changes,
        }


class DiffCompareAgent:
    """Analyzes change scope: LOC, missing tests, large single-file diffs."""

    def analyze(self, files: list[dict]) -> DiffCompareResult:
        parsed = parse_patch_files(files)
        findings: list[ReviewFinding] = []
        loc_added = 0
        loc_removed = 0
        paths: list[str] = []
        has_tests = False

        for diff_file in parsed:
            paths.append(diff_file.path)
            loc_added += diff_file.additions
            loc_removed += diff_file.deletions
            if _TEST_PATH.search(diff_file.path):
                has_tests = True

            if diff_file.additions > 200 and not _TEST_PATH.search(diff_file.path):
                findings.append(
                    ReviewFinding(
                        severity=Severity.SUGGESTION,
                        dimension="change_scope",
                        message=f"Large change in single file ({diff_file.additions} additions)",
                        file=diff_file.path,
                    )
                )

        if loc_added > 50 and not has_tests:
            findings.append(
                ReviewFinding(
                    severity=Severity.WARNING,
                    dimension="change_scope",
                    message="Significant logic change without accompanying test changes",
                )
            )

        return DiffCompareResult(
            files=parsed,
            findings=findings,
            loc_added=loc_added,
            loc_removed=loc_removed,
            files_changed=paths,
            has_test_changes=has_tests,
        )
