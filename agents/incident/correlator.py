"""Alert correlation and incident grouping."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any


@dataclass
class AlertEvent:
    alert_id: str
    alert_name: str
    severity: str
    service: str
    timestamp: datetime
    description: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class CorrelatedIncident:
    incident_id: str
    alerts: list[AlertEvent] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    deploy_events: list[dict] = field(default_factory=list)
    first_seen: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "alert_count": len(self.alerts),
            "services": self.services,
            "deploy_events": self.deploy_events,
            "first_seen": self.first_seen.isoformat() if self.first_seen else None,
        }


def correlate_alerts(
    alerts: list[AlertEvent],
    *,
    window_minutes: int = 5,
) -> list[CorrelatedIncident]:
    if not alerts:
        return []

    sorted_alerts = sorted(alerts, key=lambda a: a.timestamp)
    incidents: list[CorrelatedIncident] = []
    current: CorrelatedIncident | None = None

    for alert in sorted_alerts:
        if current is None:
            current = CorrelatedIncident(
                incident_id=f"inc-{alert.alert_id[:8]}",
                alerts=[alert],
                services=[alert.service] if alert.service else [],
                first_seen=alert.timestamp,
            )
            continue

        delta = alert.timestamp - current.alerts[-1].timestamp
        if delta <= timedelta(minutes=window_minutes):
            current.alerts.append(alert)
            if alert.service and alert.service not in current.services:
                current.services.append(alert.service)
        else:
            incidents.append(current)
            current = CorrelatedIncident(
                incident_id=f"inc-{alert.alert_id[:8]}",
                alerts=[alert],
                services=[alert.service] if alert.service else [],
                first_seen=alert.timestamp,
            )

    if current is not None:
        incidents.append(current)
    return incidents


def _to_utc_naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def detect_deploy_correlation(
    incident: CorrelatedIncident, deploy_events: list[dict]
) -> list[dict]:
    if not incident.first_seen:
        return []
    first_seen = _to_utc_naive(incident.first_seen)
    window_start = first_seen - timedelta(hours=2)
    correlated = []
    for event in deploy_events:
        ts_str = event.get("timestamp", "")
        try:
            ts = _to_utc_naive(datetime.fromisoformat(ts_str.replace("Z", "+00:00")))
        except ValueError:
            continue
        if window_start <= ts <= first_seen:
            correlated.append(event)
    incident.deploy_events = correlated
    return correlated
