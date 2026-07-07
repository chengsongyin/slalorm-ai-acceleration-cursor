"""Test case generation from coverage gaps."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class GeneratedTest:
    file_path: str
    test_code: str
    language: str
    target_file: str
    confidence: float = 0.7

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_path": self.file_path,
            "test_code": self.test_code,
            "language": self.language,
            "target_file": self.target_file,
            "confidence": self.confidence,
        }


def detect_language(path: str) -> str:
    if path.endswith(".py"):
        return "python"
    if path.endswith((".ts", ".tsx", ".js", ".jsx")):
        return "typescript"
    if path.endswith(".java"):
        return "java"
    if path.endswith(".go"):
        return "go"
    return "unknown"


def _test_path_for(source: str, language: str) -> str:
    if language == "python":
        source.replace("/", ".").removesuffix(".py")
        parts = source.split("/")
        if "src" in parts:
            idx = parts.index("src")
            ".".join(parts[idx + 1 :]).removesuffix(".py")
            return f"tests/test_{parts[-1]}"
        return f"tests/test_{parts[-1]}"
    if language == "typescript":
        return source.replace("/src/", "/tests/").replace(".ts", ".test.ts")
    if language == "java":
        name = source.split("/")[-1].replace(".java", "Test.java")
        return source.replace("main", "test").rsplit("/", 1)[0] + "/" + name
    if language == "go":
        return source.replace(".go", "_test.go")
    return f"tests/test_{source.split('/')[-1]}"


def generate_tests_for_gaps(
    gaps: list[dict],
    *,
    test_patterns: str = "",
) -> list[GeneratedTest]:
    """Generate scaffold tests for uncovered changed files."""
    generated: list[GeneratedTest] = []
    for gap in gaps:
        path = gap.get("file", "")
        if not path or gap.get("issue") == "no_coverage_data":
            language = detect_language(path)
            if language == "unknown":
                continue
            test_path = _test_path_for(path, language)
            code = _scaffold_test(path, language, test_patterns)
            generated.append(
                GeneratedTest(
                    file_path=test_path,
                    test_code=code,
                    language=language,
                    target_file=path,
                    confidence=0.65,
                )
            )
        elif gap.get("issue") in {"below_threshold", "regression"}:
            language = detect_language(path)
            if language == "unknown":
                continue
            test_path = _test_path_for(path, language)
            uncovered = gap.get("uncovered_lines", [])
            code = _scaffold_test(path, language, test_patterns, uncovered_lines=uncovered)
            generated.append(
                GeneratedTest(
                    file_path=test_path,
                    test_code=code,
                    language=language,
                    target_file=path,
                    confidence=0.75,
                )
            )
    return generated


def _scaffold_test(
    source: str,
    language: str,
    patterns: str,
    uncovered_lines: list[int] | None = None,
) -> str:
    lines_note = f" lines {uncovered_lines[:5]}" if uncovered_lines else ""
    ai_header = "# ai-generated — please refine\n"
    header = "// ai-generated — please refine\n" if language != "python" else ai_header

    if language == "python":
        module = source.replace("/", ".").removesuffix(".py")
        return (
            f"{header}"
            f'"""Tests for {module}{lines_note}."""\n\n'
            f"import pytest\n\n\n"
            f"def test_{source.split('/')[-1].removesuffix('.py')}_smoke():\n"
            f"    # TODO: cover changed logic in {source}\n"
            f"    assert True\n"
        )
    if language == "typescript":
        return (
            f"{header}"
            f"import {{ describe, it, expect }} from 'vitest';\n\n"
            f"describe('{source}', () => {{\n"
            f"  it('covers changed logic{lines_note}', () => {{\n"
            f"    expect(true).toBe(true);\n"
            f"  }});\n"
            f"}});\n"
        )
    if language == "java":
        class_name = source.split("/")[-1].replace(".java", "")
        return (
            f"{header}"
            f"import org.junit.jupiter.api.Test;\n"
            f"import static org.junit.jupiter.api.Assertions.*;\n\n"
            f"class {class_name}Test {{\n"
            f"    @Test\n"
            f"    void coversChangedLogic() {{\n"
            f"        // TODO: cover {source}{lines_note}\n"
            f"        assertTrue(true);\n"
            f"    }}\n"
            f"}}\n"
        )
    if language == "go":
        return (
            f"{header}"
            f"package main\n\n"
            f'import "testing"\n\n'
            f"func TestChangedLogic(t *testing.T) {{\n"
            f"    // TODO: cover {source}{lines_note}\n"
            f"}}\n"
        )
    return f"{header}# TODO: tests for {source}\n"
