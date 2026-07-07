# Delivery AI — Software Delivery Acceleration Platform

AI-powered platform that compresses delivery timelines for large engineering organizations through three specialized agents:

1. **Review Agent** — AI-first PR review via GitHub App (structured findings, risk labels, check runs)
2. **Test Agent** — Changed-file coverage analysis and test generation via GitHub Actions
3. **Incident Agent** — Azure Monitor alert triage with App Insights queries and owner routing

```
GitHub PR ──► Review Agent ──► PR comments + checks
GitHub Actions ──► Test Agent ──► coverage gates + generated tests
Azure Monitor ──► Incident Agent ──► incident briefs + owner routing
         │                │                    │
         └────────────────┴────────────────────┘
                    Delivery Intelligence Layer
              (orchestrator, RAG, policy, tracing)
```

## Quick start

### 1. Install

```bash
cp .env.example .env
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Start Qdrant (optional, for knowledge RAG)

```bash
docker compose up -d qdrant
```

### 3. Ingest knowledge corpus

```bash
CI_FAKE_EMBEDDINGS=true delivery-ingest --data-dir ./data --recreate
```

### 4. Run API server

```bash
delivery-api
# Health: http://localhost:8080/health
```

### 5. Run tests

```bash
CI_FAKE_EMBEDDINGS=true pytest tests/ -v
```

## Project structure

```
delivery_core/      # Shared orchestrator, policy engine, retriever
agents/
  review/           # PR diff analysis, review formatting
  test/             # Coverage parsing, test generation
  incident/         # Alert correlation, incident briefs
integrations/
  github/           # GitHub App, webhooks, API client
  azure/            # Azure Monitor, App Insights
knowledge/          # Qdrant ingestion pipeline
api/                # FastAPI gateway (webhooks + REST)
deploy/             # Docker, GitHub Actions reusable workflows
pilot/              # Pilot rollout config and success metrics
data/               # Sample ADRs, runbooks, coding standards, service catalog
```

## GitHub integration

Register a GitHub App with `pull_requests: write`, `checks: write`, `contents: read`.

Point the PR webhook to:

```
POST https://<your-host>/webhooks/github
```

Or call the review API directly:

```bash
curl -X POST http://localhost:8080/api/review \
  -H "Content-Type: application/json" \
  -d '{"title": "My PR", "files": [{"filename": "src/a.py", "patch": "..."}]}'
```

## Test coverage workflow

Add to your repo's GitHub Actions:

```yaml
jobs:
  delivery-ai-coverage:
    uses: your-org/delivery-ai/.github/workflows/test-coverage.yml@main
    with:
      min_changed_coverage: "0.5"
      block_regression: true
      delivery_ai_url: https://delivery-ai.example.com
```

Copy [`deploy/delivery-ai.yml.example`](deploy/delivery-ai.yml.example) to your repo root as `delivery-ai.yml` to configure per-repo thresholds.

## Azure Monitor integration

Configure alert action group webhook:

```
POST https://<your-host>/webhooks/azure/monitor
```

Set `APPINSIGHTS_APP_ID` and `APPINSIGHTS_API_KEY` in `.env` for live Kusto queries.

## CLI tools

| Command | Description |
|---------|-------------|
| `delivery-api` | Start FastAPI gateway |
| `delivery-ingest` | Ingest knowledge corpus into Qdrant |
| `delivery-review` | Run review agent on a diff JSON file |
| `delivery-test` | Run test agent on coverage XML |
| `delivery-incident` | Triage an Azure alert payload |
| `delivery-monitor` | Aggregate agent trace metrics |
| `delivery-pipeline` | Run ingest → eval → promote pipeline |

## Pilot rollout

See [`pilot/ROLLOUT.md`](pilot/ROLLOUT.md) for the two-team pilot plan, success metrics, and go/no-go criteria.

## Governance

- Human-in-the-loop by default — agents recommend, humans approve
- Every agent action logged with trace ID (`GET /metrics`)
- Per-repo opt-out via `delivery-ai.yml`
- Agent versions promoted only after eval gates pass
