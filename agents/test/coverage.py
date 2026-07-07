"""Coverage report parsing and changed-file analysis."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FileCoverage:
    path: str
    line_rate: float
    lines_covered: int
    lines_valid: int
    uncovered_lines: list[int] = field(default_factory=list)


@dataclass
class CoverageReport:
    files: dict[str, FileCoverage] = field(default_factory=dict)
    overall_rate: float = 0.0

    def get(self, path: str) -> FileCoverage | None:
        normalized = _normalize_path(path)
        if normalized in self.files:
            return self.files[normalized]
        for key, cov in self.files.items():
            if key.endswith(normalized) or normalized.endswith(key):
                return cov
        return None


@dataclass
class CoverageDiff:
    changed_files: list[str]
    gaps: list[dict] = field(default_factory=list)
    passed: bool = True
    message: str = ""

    def to_dict(self) -> dict:
        return {
            "changed_files": self.changed_files,
            "gaps": self.gaps,
            "passed": self.passed,
            "message": self.message,
        }


def _normalize_path(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def parse_coverage_xml(path: Path) -> CoverageReport:
    tree = ET.parse(path)
    root = tree.getroot()
    report = CoverageReport()

    if root.tag == "coverage":
        report.overall_rate = float(root.attrib.get("line-rate", 0.0))
        packages = root.findall(".//package")
        for package in packages:
            for class_elem in package.findall("classes/class"):
                filename = class_elem.attrib.get("filename", "")
                line_rate = float(class_elem.attrib.get("line-rate", 0.0))
                lines = class_elem.findall("lines/line")
                covered = sum(1 for line in lines if int(line.attrib.get("hits", 0)) > 0)
                valid = len(lines)
                uncovered = [
                    int(line.attrib.get("number", 0))
                    for line in lines
                    if int(line.attrib.get("hits", 0)) == 0
                ]
                report.files[_normalize_path(filename)] = FileCoverage(
                    path=_normalize_path(filename),
                    line_rate=line_rate,
                    lines_covered=covered,
                    lines_valid=valid,
                    uncovered_lines=uncovered,
                )
    return report


def parse_changed_files(diff_text: str) -> list[str]:
    paths: list[str] = []
    for line in diff_text.splitlines():
        match = re.match(r"^\+\+\+ b/(.+)$", line)
        if match:
            paths.append(_normalize_path(match.group(1)))
    return paths


def diff_coverage(
    report: CoverageReport,
    changed_files: list[str],
    *,
    min_rate: float = 0.0,
    block_regression: bool = True,
    base_report: CoverageReport | None = None,
) -> CoverageDiff:
    gaps: list[dict] = []
    passed = True
    messages: list[str] = []

    for path in changed_files:
        if path.endswith((".md", ".txt", ".json", ".yaml", ".yml")):
            continue
        cov = report.get(path)
        if cov is None:
            gaps.append({"file": path, "issue": "no_coverage_data", "rate": 0.0})
            if min_rate > 0:
                passed = False
            continue

        if cov.line_rate < min_rate or (cov.lines_valid > 0 and cov.line_rate == 0.0):
            gaps.append(
                {
                    "file": path,
                    "issue": "below_threshold",
                    "rate": cov.line_rate,
                    "uncovered_lines": cov.uncovered_lines[:20],
                }
            )
            passed = False

        if block_regression and base_report is not None:
            base = base_report.get(path)
            if base is not None and cov.line_rate < base.line_rate - 0.001:
                gaps.append(
                    {
                        "file": path,
                        "issue": "regression",
                        "rate": cov.line_rate,
                        "previous_rate": base.line_rate,
                    }
                )
                passed = False

    if gaps:
        messages.append(f"{len(gaps)} changed file(s) with coverage gaps")
    else:
        messages.append("All changed files meet coverage policy")

    return CoverageDiff(
        changed_files=changed_files,
        gaps=gaps,
        passed=passed,
        message="; ".join(messages),
    )
