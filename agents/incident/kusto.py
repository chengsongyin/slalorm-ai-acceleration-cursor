"""Kusto query templates for App Insights."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class KustoQuery:
    name: str
    query: str
    description: str


TEMPLATES: dict[str, KustoQuery] = {
    "error_spike": KustoQuery(
        name="error_spike",
        description="Top exceptions in the last 30 minutes",
        query=(
            "exceptions\n"
            "| where timestamp > ago(30m)\n"
            "| summarize count() by problemId, outerMessage\n"
            "| order by count_ desc\n"
            "| take 10"
        ),
    ),
    "latency": KustoQuery(
        name="latency",
        description="P95 request latency by operation",
        query=(
            "requests\n"
            "| where timestamp > ago(30m)\n"
            "| summarize percentile(duration, 95) by name\n"
            "| order by percentile_duration_95 desc\n"
            "| take 10"
        ),
    ),
    "deploy_correlation": KustoQuery(
        name="deploy_correlation",
        description="Recent deployment events",
        query=(
            "traces\n"
            "| where timestamp > ago(2h)\n"
            "| where message contains 'deployment' or message contains 'release'\n"
            "| project timestamp, message, cloud_RoleName\n"
            "| order by timestamp desc\n"
            "| take 20"
        ),
    ),
}


def get_queries_for_alert(alert_type: str) -> list[KustoQuery]:
    mapping = {
        "error_rate": ["error_spike", "deploy_correlation"],
        "latency": ["latency", "deploy_correlation"],
        "availability": ["error_spike", "latency"],
    }
    keys = mapping.get(alert_type, ["error_spike", "deploy_correlation"])
    return [TEMPLATES[k] for k in keys if k in TEMPLATES]
