"""Azure Monitor alert webhook parsing."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


@dataclass
class AzureAlertPayload:
    alert_id: str
    alert_name: str
    severity: str
    service: str
    description: str
    alert_type: str
    raw: dict[str, Any]

    def to_agent_payload(self) -> dict[str, Any]:
        return {
            "alerts": [
                {
                    "alert_id": self.alert_id,
                    "alert_name": self.alert_name,
                    "severity": self.severity,
                    "service": self.service,
                    "description": self.description,
                    "timestamp": self.raw.get("timestamp"),
                }
            ],
            "alert_type": self.alert_type,
            "severity": self.severity,
            "deploy_events": self.raw.get("deploy_events", []),
        }


def parse_azure_monitor_webhook(body: bytes) -> AzureAlertPayload:
    """Parse Azure Monitor common alert schema."""
    data = json.loads(body)
    essentials = data.get("data", {}).get("essentials", data.get("essentials", data))
    alert_context = data.get("data", {}).get("alertContext", {})

    alert_id = essentials.get("alertId", essentials.get("alertRule", "unknown"))
    alert_name = essentials.get("alertRule", essentials.get("description", "Azure Monitor Alert"))
    severity = essentials.get("severity", "Sev2")
    description = essentials.get("description", "")

    service = "unknown"
    dimensions = alert_context.get("condition", {}).get("allOf", [])
    service_keys = {"cloudrolename", "servicename", "resource"}
    for dim in dimensions:
        for key, value in dim.get("dimensions", {}).items():
            if key.lower().replace("_", "") in service_keys:
                service = str(value)
                break
        if service != "unknown":
            break

    name_lower = alert_name.lower()
    if service == "unknown":
        for token in ("payment-api", "checkout-service", "user-api", "platform-gateway"):
            if token in name_lower:
                service = token
                break

    alert_type = "error_rate"
    if "latency" in name_lower or "duration" in name_lower:
        alert_type = "latency"
    elif "availability" in name_lower:
        alert_type = "availability"

    return AzureAlertPayload(
        alert_id=str(alert_id),
        alert_name=alert_name,
        severity=severity,
        service=service,
        description=description,
        alert_type=alert_type,
        raw=data,
    )
