"""FastAPI gateway for delivery agents."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from agents.incident.agent import IncidentAgent
from agents.test.agent import CoverageAgent
from integrations.azure.appinsights import AppInsightsClient
from integrations.azure.monitor import parse_azure_monitor_webhook
from integrations.github.app import GitHubReviewHandler
from integrations.github.webhooks import PullRequestEvent, verify_signature
from mlops.monitoring import aggregate
from mlops.tracing import load_traces

load_dotenv()

app = FastAPI(
    title="Delivery AI Platform",
    description="AI-powered software delivery acceleration platform",
    version="0.1.0",
)

_service_catalog: dict[str, dict[str, str]] = {}
_STATIC_DIR = Path(__file__).parent / "static"


def _load_service_catalog() -> dict[str, dict[str, str]]:
    global _service_catalog
    if _service_catalog:
        return _service_catalog
    catalog_path = Path("data/service_catalog/services.yaml")
    if catalog_path.exists():
        _service_catalog = yaml.safe_load(catalog_path.read_text()) or {}
    return _service_catalog


@app.get("/")
def root() -> RedirectResponse:
    return RedirectResponse(url="/ui")


@app.get("/ui")
def ui_console() -> FileResponse:
    return FileResponse(_STATIC_DIR / "index.html")


if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> dict[str, Any]:
    return aggregate(load_traces())


@app.post("/webhooks/github")
async def github_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
) -> JSONResponse:
    body = await request.body()
    if not verify_signature(body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    payload = json.loads(body)

    if x_github_event == "pull_request":
        event = PullRequestEvent.from_payload(payload)
        handler = GitHubReviewHandler()
        result = handler.handle_pr_event(event)
        return JSONResponse(result.to_dict())

    if x_github_event == "issue_comment":
        return JSONResponse(_handle_review_feedback(payload))

    return JSONResponse({"status": "ignored", "event": x_github_event})


def _handle_review_feedback(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle thumbs up/down reactions on Delivery AI review comments."""
    from agents.review.feedback import FeedbackCollector

    comment = payload.get("comment", {})
    body = comment.get("body", "")
    if "Delivery AI Review" not in body:
        return {"status": "ignored", "reason": "not a delivery-ai comment"}

    reaction = payload.get("action", "")
    if reaction not in {"created", "edited"}:
        return {"status": "ignored", "reason": f"action={reaction}"}

    issue = payload.get("issue", {})
    repo = payload.get("repository", {})
    pr = f"{repo.get('owner', {}).get('login', '')}/{repo.get('name', '')}#{issue.get('number', 0)}"
    sender = payload.get("sender", {}).get("login", "")

    collector = FeedbackCollector()
    feedback = collector.record(
        trace_id=_extract_trace_id(body),
        pr=pr,
        finding_id="review-comment",
        dimension="overall",
        verdict="accepted" if "lgtm" in body.lower() else "noted",
        reviewer=sender,
        message=body[:200],
    )
    return {"status": "recorded", "feedback": feedback.to_dict()}


def _extract_trace_id(comment_body: str) -> str:
    for line in comment_body.splitlines():
        if "**Trace:**" in line:
            return line.split("`")[1] if "`" in line else "unknown"
    return "unknown"


@app.post("/api/review/feedback")
async def review_feedback_api(request: Request) -> JSONResponse:
    """Record explicit feedback on a review finding."""
    from agents.review.feedback import FeedbackCollector

    payload = await request.json()
    collector = FeedbackCollector()
    feedback = collector.record(
        trace_id=payload.get("trace_id", ""),
        pr=payload.get("pr", ""),
        finding_id=payload.get("finding_id", ""),
        dimension=payload.get("dimension", ""),
        verdict=payload.get("verdict", ""),
        reviewer=payload.get("reviewer", ""),
        message=payload.get("message", ""),
    )
    return JSONResponse(feedback.to_dict())


@app.post("/webhooks/azure/monitor")
async def azure_monitor_webhook(request: Request) -> JSONResponse:
    body = await request.body()
    alert = parse_azure_monitor_webhook(body)

    appinsights = AppInsightsClient()
    query_results = appinsights.query_templates(alert.alert_type)

    agent_payload = alert.to_agent_payload()
    agent = IncidentAgent(service_catalog=_load_service_catalog())
    brief = agent.triage(agent_payload)

    return JSONResponse(
        {
            "brief": brief.to_dict(),
            "markdown": brief.to_markdown(),
            "appinsights_queries": query_results,
        }
    )


@app.post("/api/test/coverage")
async def test_coverage(request: Request) -> JSONResponse:
    """Analyze coverage report uploaded from GitHub Actions."""
    form = await request.form()
    coverage_file = form.get("coverage")
    diff_text = str(form.get("diff", ""))
    min_rate = float(str(form.get("min_rate", "0")))

    if coverage_file is None:
        raise HTTPException(status_code=400, detail="coverage file required")

    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        content = await coverage_file.read()
        tmp.write(content)
        tmp_path = Path(tmp.name)

    agent = CoverageAgent()
    result = agent.analyze(tmp_path, diff_text=diff_text, min_rate=min_rate)
    tmp_path.unlink(missing_ok=True)
    return JSONResponse(result.to_dict())


@app.post("/api/incident")
async def incident_api(request: Request) -> JSONResponse:
    """Triage an incident from a simplified agent payload (for local UI testing)."""
    payload = await request.json()
    agent = IncidentAgent(service_catalog=_load_service_catalog())
    brief = agent.triage(payload)
    return JSONResponse(
        {
            "brief": brief.to_dict(),
            "markdown": brief.to_markdown(),
        }
    )


@app.post("/api/admin/ingest")
async def admin_ingest(
    request: Request,
    x_api_key: str | None = Header(default=None),
) -> JSONResponse:
    """Ingest bundled knowledge into Qdrant (used by deploy pipeline)."""
    secret = os.getenv("API_SECRET_KEY", "")
    if not secret or x_api_key != secret:
        raise HTTPException(status_code=401, detail="Unauthorized")

    from knowledge.ingest import ingest_directory

    payload: dict[str, Any] = {}
    if request.headers.get("content-type", "").startswith("application/json"):
        body = await request.body()
        if body:
            payload = json.loads(body)

    data_dir = Path(payload.get("data_dir", "data"))
    recreate = bool(payload.get("recreate", False))
    count = ingest_directory(data_dir, recreate=recreate)
    return JSONResponse({"status": "ok", "chunks": count, "recreate": recreate})


@app.post("/api/review")
async def review_api(request: Request) -> JSONResponse:
    payload = await request.json()
    files = payload.get("files", [])
    title = payload.get("title", "")
    from agents.review.agent import ReviewAgent

    agent = ReviewAgent()
    result = agent.review_pr(files, pr_title=title)
    return JSONResponse(result.to_dict())


def main() -> None:
    import uvicorn

    host = os.getenv("API_HOST", "0.0.0.0")
    port = int(os.getenv("API_PORT", "8080"))
    uvicorn.run("api.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
