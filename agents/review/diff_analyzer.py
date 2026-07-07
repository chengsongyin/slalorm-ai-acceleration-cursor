"""Backward-compatible analyze_diff wrapper."""

from __future__ import annotations

from agents.review.models import DiffAnalysis, Severity
from agents.review.subagents.diff_compare import DiffCompareAgent
from agents.review.subagents.security import SecurityAgent


def analyze_diff(files: list[dict]) -> DiffAnalysis:
    """Backward-compatible composite analysis via DiffCompare + Security agents."""
    diff_result = DiffCompareAgent().analyze(files)
    security_result = SecurityAgent().analyze(files)
    findings = diff_result.findings + security_result.findings
    blockers = sum(1 for f in findings if f.severity == Severity.BLOCKER)
    return DiffAnalysis(
        files=diff_result.files,
        findings=findings,
        loc_added=diff_result.loc_added,
        loc_removed=diff_result.loc_removed,
        files_changed=diff_result.files_changed,
        has_test_changes=diff_result.has_test_changes,
        blocker_count=blockers,
    )
