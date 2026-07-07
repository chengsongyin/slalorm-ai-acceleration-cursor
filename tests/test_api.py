"""API endpoint tests."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_review_api():
    payload = {
        "title": "Add payment handler",
        "files": [
            {
                "filename": "src/payment.py",
                "status": "modified",
                "patch": "@@ -1 +1,2 @@\n+password = 'secret'\n",
            }
        ],
    }
    response = client.post("/api/review", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "comment" in data
    assert data["analysis"]["blocker_count"] >= 1


def test_azure_monitor_webhook():
    payload = {
        "data": {
            "essentials": {
                "alertId": "test-alert",
                "alertRule": "Error rate on payment-api",
                "severity": "Sev2",
            },
            "alertContext": {
                "condition": {"allOf": [{"dimensions": {"cloud_RoleName": "payment-api"}}]}
            },
        }
    }
    response = client.post("/webhooks/azure/monitor", content=json.dumps(payload))
    assert response.status_code == 200
    data = response.json()
    assert "brief" in data
    assert "markdown" in data
    assert data["brief"]["owner_team"] == "payments-team"


def test_review_feedback_api(tmp_path, monkeypatch):
    feedback_path = tmp_path / "feedback.jsonl"
    monkeypatch.setattr(
        "agents.review.feedback.DEFAULT_FEEDBACK_PATH", feedback_path
    )

    response = client.post(
        "/api/review/feedback",
        json={
            "trace_id": "trace-abc",
            "pr": "org/repo#5",
            "finding_id": "sec-001",
            "dimension": "security",
            "verdict": "rejected",
            "reviewer": "senior1",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["verdict"] == "rejected"
    assert feedback_path.exists()
