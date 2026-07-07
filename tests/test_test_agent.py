"""Test agent tests."""

from __future__ import annotations

from pathlib import Path

from agents.test.agent import CoverageAgent
from agents.test.coverage import diff_coverage, parse_coverage_xml
from agents.test.generator import generate_tests_for_gaps

COVERAGE_XML = """<?xml version="1.0" ?>
<coverage line-rate="0.5" version="1.0">
  <packages>
    <package name="src" line-rate="0.5">
      <classes>
        <class name="handler" filename="src/handler.py" line-rate="0.0">
          <lines>
            <line number="1" hits="0"/>
            <line number="2" hits="0"/>
            <line number="3" hits="0"/>
          </lines>
        </class>
        <class name="service" filename="src/service.py" line-rate="1.0">
          <lines>
            <line number="1" hits="1"/>
            <line number="2" hits="1"/>
          </lines>
        </class>
      </classes>
    </package>
  </packages>
</coverage>
"""


def test_parse_coverage_xml(tmp_path: Path):
    path = tmp_path / "coverage.xml"
    path.write_text(COVERAGE_XML)
    report = parse_coverage_xml(path)
    handler = report.get("src/handler.py")
    assert handler is not None
    assert handler.line_rate == 0.0
    assert handler.uncovered_lines == [1, 2, 3]


def test_diff_coverage_fails_on_zero_coverage(tmp_path: Path):
    path = tmp_path / "coverage.xml"
    path.write_text(COVERAGE_XML)
    report = parse_coverage_xml(path)
    result = diff_coverage(report, ["src/handler.py"], min_rate=0.5)
    assert not result.passed
    assert len(result.gaps) == 1


def test_generate_tests_for_gaps():
    gaps = [
        {
            "file": "src/handler.py",
            "issue": "below_threshold",
            "rate": 0.0,
            "uncovered_lines": [1, 2],
        }
    ]
    tests = generate_tests_for_gaps(gaps)
    assert len(tests) == 1
    assert tests[0].language == "python"
    assert "ai-generated" in tests[0].test_code


def test_test_agent_end_to_end(tmp_path: Path):
    path = tmp_path / "coverage.xml"
    path.write_text(COVERAGE_XML)
    diff = "+++ b/src/handler.py\n"
    agent = CoverageAgent()
    result = agent.analyze(path, diff_text=diff, min_rate=0.5)
    assert not result.coverage_diff.passed
    assert result.generated_tests
    assert "Delivery AI Test Coverage" in result.comment
