"""Aggregate trace metrics for agent observability."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from mlops.tracing import DEFAULT_TRACE_PATH, load_traces


def aggregate(traces: list[dict[str, Any]]) -> dict[str, Any]:
    by_agent: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trace in traces:
        by_agent[trace.get("agent", "unknown")].append(trace)

    summary: dict[str, Any] = {"total_runs": len(traces), "agents": {}}
    for agent, runs in by_agent.items():
        durations = [
            sum(span.get("duration_ms", 0) for span in run.get("spans", [])) for run in runs
        ]
        errors = sum(1 for run in runs if run.get("error"))
        confidences = [run.get("confidence", 0.0) for run in runs if run.get("confidence")]
        summary["agents"][agent] = {
            "runs": len(runs),
            "error_rate": round(errors / len(runs), 3) if runs else 0.0,
            "avg_duration_ms": round(sum(durations) / len(durations), 2) if durations else 0.0,
            "avg_confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0.0,
        }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate agent trace metrics")
    parser.add_argument("--trace-path", type=Path, default=DEFAULT_TRACE_PATH)
    args = parser.parse_args()
    traces = load_traces(args.trace_path)
    print(json.dumps(aggregate(traces), indent=2))


if __name__ == "__main__":
    main()
