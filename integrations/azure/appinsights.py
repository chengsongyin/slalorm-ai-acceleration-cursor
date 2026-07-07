"""App Insights query client."""

from __future__ import annotations

import os
from typing import Any

import httpx

from agents.incident.kusto import KustoQuery


class AppInsightsClient:
    """Execute Kusto queries against Azure Application Insights."""

    def __init__(
        self,
        app_id: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.app_id = app_id or os.getenv("APPINSIGHTS_APP_ID", "")
        self.api_key = api_key or os.getenv("APPINSIGHTS_API_KEY", "")
        self.base_url = f"https://api.applicationinsights.io/v1/apps/{self.app_id}"

    @property
    def configured(self) -> bool:
        return bool(self.app_id and self.api_key)

    def query(self, kusto: str | KustoQuery) -> dict[str, Any]:
        if not self.configured:
            return {"tables": [], "mock": True, "query": str(kusto)}

        query_text = kusto.query if isinstance(kusto, KustoQuery) else kusto
        url = f"{self.base_url}/query"
        headers = {"X-Api-Key": self.api_key}
        with httpx.Client(timeout=60.0) as client:
            response = client.get(url, headers=headers, params={"query": query_text})
            response.raise_for_status()
            return response.json()

    def query_templates(self, alert_type: str) -> list[dict[str, Any]]:
        from agents.incident.kusto import get_queries_for_alert

        results = []
        for template in get_queries_for_alert(alert_type):
            results.append({"name": template.name, "result": self.query(template)})
        return results
