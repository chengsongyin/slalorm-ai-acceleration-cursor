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


def test_ui_console():
    response = client.get("/ui")
    assert response.status_code == 200
    assert "Delivery AI" in response.text


def test_root_redirects_to_ui():
    response = client.get("/", follow_redirects=False)
    assert response.status_code in {307, 308}
    assert response.headers.get("location") == "/ui"


def test_incident_api():
    payload = {
        "alert_type": "error_rate",
        "severity": "sev2",
        "alerts": [
            {
                "alert_id": "test",
                "alert_name": "Error rate on payment-api",
                "severity": "sev2",
                "service": "payment-api",
            }
        ],
    }
    response = client.post("/api/incident", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "brief" in data
    assert "markdown" in data


def test_admin_ingest_requires_key(monkeypatch):
    monkeypatch.setenv("API_SECRET_KEY", "test-secret")
    response = client.post("/api/admin/ingest", json={"recreate": False})
    assert response.status_code == 401


def test_admin_ingest_ok(monkeypatch):
    monkeypatch.setenv("API_SECRET_KEY", "test-secret")

    def _fake_ingest(data_dir, recreate=False):
        assert recreate is True
        return 12

    monkeypatch.setattr("knowledge.ingest.ingest_directory", _fake_ingest)
    response = client.post(
        "/api/admin/ingest",
        json={"recreate": True},
        headers={"X-API-Key": "test-secret"},
    )
    assert response.status_code == 200
    assert response.json()["chunks"] == 12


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
