"""Security Agent — hard gate for secrets and unsafe patterns."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from agents.review.models import ReviewFinding, Severity, parse_patch_files

_SECRET_PATTERNS = [
    (re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*=\s*['\"][^'\"]+['\"]"), "security"),
    (re.compile(r"-----BEGIN (RSA |EC )?PRIVATE KEY-----"), "security"),
]

_UNSAFE_PATTERNS = [
    (re.compile(r"eval\s*\("), "correctness"),
    (re.compile(r"exec\s*\("), "correctness"),
    (re.compile(r"innerHTML\s*="), "security"),
    (re.compile(r"pickle\.loads"), "security"),
]

_AUTH_PATH = re.compile(r"(auth|login|session|token|oauth|jwt|permission|rbac)", re.IGNORECASE)


@dataclass
class SecurityResult:
    agent: str = "security"
    findings: list[ReviewFinding] = field(default_factory=list)
    gate_triggered: bool = False

    @property
    def blocker_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.BLOCKER)

    def to_dict(self) -> dict:
        return {
            "agent": self.agent,
            "findings": [f.to_dict() for f in self.findings],
            "gate_triggered": self.gate_triggered,
            "blocker_count": self.blocker_count,
        }


class SecurityAgent:
    """Scans diffs for secrets, unsafe patterns, and auth-path changes."""

    def analyze(
        self,
        files: list[dict],
        *,
        sarif: dict[str, Any] | None = None,
    ) -> SecurityResult:
        parsed = parse_patch_files(files)
        findings: list[ReviewFinding] = []

        for diff_file in parsed:
            added_lines = [
                line[1:]
                for line in diff_file.patch.splitlines()
                if line.startswith("+") and not line.startswith("+++")
            ]
            for line_no, line in enumerate(added_lines, start=1):
                for pattern, dimension in _SECRET_PATTERNS:
                    if pattern.search(line):
                        findings.append(
                            ReviewFinding(
                                severity=Severity.BLOCKER,
                                dimension=dimension,
                                message="Possible secret or credential in diff",
                                file=diff_file.path,
                                line=line_no,
                            )
                        )
                for pattern, dimension in _UNSAFE_PATTERNS:
                    if pattern.search(line):
                        findings.append(
                            ReviewFinding(
                                severity=Severity.WARNING,
                                dimension=dimension,
                                message=f"Potentially unsafe pattern: {pattern.pattern}",
                                file=diff_file.path,
                                line=line_no,
                            )
                        )

            if _AUTH_PATH.search(diff_file.path) and diff_file.additions > 0:
                findings.append(
                    ReviewFinding(
                        severity=Severity.WARNING,
                        dimension="security",
                        message="Auth-related path modified — requires careful review",
                        file=diff_file.path,
                    )
                )

        if sarif:
            findings.extend(self._parse_sarif(sarif))

        blocker_count = sum(1 for f in findings if f.severity == Severity.BLOCKER)
        return SecurityResult(
            findings=findings,
            gate_triggered=blocker_count > 0,
        )

    def _parse_sarif(self, sarif: dict[str, Any]) -> list[ReviewFinding]:
        findings: list[ReviewFinding] = []
        for run in sarif.get("runs", []):
            for result in run.get("results", []):
                level = result.get("level", "warning")
                severity = Severity.BLOCKER if level == "error" else Severity.WARNING
                location = result.get("locations", [{}])[0]
                physical = location.get("physicalLocation", {})
                artifact = physical.get("artifactLocation", {})
                region = physical.get("region", {})
                findings.append(
                    ReviewFinding(
                        severity=severity,
                        dimension="security",
                        message=result.get("message", {}).get("text", "SARIF finding"),
                        file=artifact.get("uri", ""),
                        line=region.get("startLine"),
                    )
                )
        return findings

    @staticmethod
    def load_sarif(path: str) -> dict[str, Any]:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
