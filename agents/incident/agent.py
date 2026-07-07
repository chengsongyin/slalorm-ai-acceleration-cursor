"""Incident agent — Azure Monitor alert triage and routing."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agents.incident.brief import IncidentBrief, build_brief
from agents.incident.correlator import AlertEvent, correlate_alerts, detect_deploy_correlation
from agents.incident.kusto import get_queries_for_alert
from delivery_core.orchestrator import DeliveryOrchestrator
from delivery_core.policy import PolicyInput
from delivery_core.retriever import InMemoryRetriever
from routing.router import ModelRouter, RouterConfig


class IncidentAgent:
    """Triage Azure Monitor alerts into actionable incident briefs."""

    def __init__(self, service_catalog: dict[str, dict[str, str]] | None = None) -> None:
        self.service_catalog = service_catalog or {}
        self.orchestrator = DeliveryOrchestrator(
            agent="incident",
            retriever=InMemoryRetriever([]),
            generate=lambda _p, _m: "",
            router=ModelRouter(RouterConfig()),
            trace_sink=None,
        )

    def triage(self, payload: dict[str, Any]) -> IncidentBrief:
        alerts = _parse_alerts(payload)
        incidents = correlate_alerts(alerts)
        incident = incidents[0] if incidents else _empty_incident()

        deploy_events = payload.get("deploy_events", [])
        detect_deploy_correlation(incident, deploy_events)

        alert_type = payload.get("alert_type", "error_rate")
        queries = get_queries_for_alert(alert_type)

        primary_service = incident.services[0] if incident.services else "unknown"
        owner = self._resolve_owner(primary_service)

        alert_name = incident.alerts[0].alert_name if incident.alerts else "alert"
        query = f"Incident on {primary_service}: {alert_name}. Retrieve runbook steps."
        policy_input = PolicyInput(
            event_type="incident",
            labels=[payload.get("severity", "sev2")],
        )

        def act(query: str, context: str, model: str, policy) -> list[str]:
            if context:
                return [line.strip("- ") for line in context.splitlines() if line.strip()][:5]
            return [
                "Check service health dashboard",
                "Review recent deployments",
                "Inspect error logs in App Insights",
            ]

        self.orchestrator.act = act
        run = self.orchestrator.run("alert_triage", query, policy_input=policy_input)
        runbook_steps = run.output if isinstance(run.output, list) else []

        brief = build_brief(
            incident,
            queries=queries,
            runbook_steps=runbook_steps,
            owner=owner,
            trace_id=run.trace_id,
        )
        return brief

    def _resolve_owner(self, service: str) -> dict[str, str]:
        if service in self.service_catalog:
            return self.service_catalog[service]
        for key, owner in self.service_catalog.items():
            if key in service or service in key:
                return owner
        return {"team": "platform-oncall", "contact": "@platform-oncall"}


def _parse_alerts(payload: dict[str, Any]) -> list[AlertEvent]:
    raw_alerts = payload.get("alerts", [payload])
    events: list[AlertEvent] = []
    for item in raw_alerts:
        ts = item.get("timestamp", datetime.now(UTC).isoformat())
        try:
            timestamp = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            timestamp = datetime.now(UTC)
        events.append(
            AlertEvent(
                alert_id=str(item.get("alert_id", item.get("id", "unknown"))),
                alert_name=item.get("alert_name", item.get("name", "Azure Monitor Alert")),
                severity=item.get("severity", "sev2"),
                service=item.get("service", item.get("cloud_RoleName", "unknown")),
                timestamp=timestamp,
                description=item.get("description", ""),
                raw=item,
            )
        )
    return events


def _empty_incident():
    from agents.incident.correlator import CorrelatedIncident

    return CorrelatedIncident(incident_id="inc-unknown", alerts=[], services=[])


def main() -> None:
    parser = argparse.ArgumentParser(description="Triage an Azure Monitor alert payload")
    parser.add_argument("payload_file", type=Path)
    parser.add_argument("--catalog", type=Path, default=None)
    args = parser.parse_args()

    catalog = {}
    if args.catalog and args.catalog.exists():
        import yaml

        catalog = yaml.safe_load(args.catalog.read_text()) or {}

    payload = json.loads(args.payload_file.read_text())
    agent = IncidentAgent(service_catalog=catalog)
    brief = agent.triage(payload)
    print(brief.to_markdown())


if __name__ == "__main__":
    main()
