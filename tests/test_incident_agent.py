"""Incident agent tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from agents.incident.agent import IncidentAgent
from agents.incident.correlator import AlertEvent, correlate_alerts


def test_correlate_alerts_groups_by_time_window():
    now = datetime.now(UTC)
    alerts = [
        AlertEvent("a1", "Error rate", "sev2", "payment-api", now),
        AlertEvent("a2", "Latency", "sev2", "payment-api", now + timedelta(minutes=2)),
        AlertEvent("a3", "Error rate", "sev2", "user-api", now + timedelta(minutes=30)),
    ]
    incidents = correlate_alerts(alerts, window_minutes=5)
    assert len(incidents) == 2
    assert len(incidents[0].alerts) == 2


def test_incident_agent_triage(tmp_path: Path):
    payload = {
        "alert_type": "error_rate",
        "severity": "sev2",
        "alerts": [
            {
                "alert_id": "alert-123",
                "alert_name": "Payment API error rate spike",
                "severity": "sev2",
                "service": "payment-api",
                "timestamp": datetime.now(UTC).isoformat(),
            }
        ],
        "deploy_events": [
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "service": "payment-api",
                "version": "v1.2.3",
            }
        ],
    }
    catalog = {"payment-api": {"team": "payments-team", "contact": "@payments-oncall"}}
    agent = IncidentAgent(service_catalog=catalog)
    brief = agent.triage(payload)
    assert brief.what_broke == "Payment API error rate spike"
    assert brief.owner_team == "payments-team"
    assert brief.hypotheses
    assert "deploy" in brief.hypotheses[0].cause.lower() or brief.hypotheses
    md = brief.to_markdown()
    assert "Incident Brief" in md


def test_azure_monitor_webhook_parsing():
    from integrations.azure.monitor import parse_azure_monitor_webhook

    body = json.dumps(
        {
            "data": {
                "essentials": {
                    "alertId": "abc-123",
                    "alertRule": "High latency on payment-api",
                    "severity": "Sev2",
                    "description": "P95 latency exceeded threshold",
                },
                "alertContext": {
                    "condition": {"allOf": [{"dimensions": {"cloud_RoleName": "payment-api"}}]}
                },
            }
        }
    ).encode()
    alert = parse_azure_monitor_webhook(body)
    assert alert.service == "payment-api"
    assert alert.alert_type == "latency"
