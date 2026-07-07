# Pilot Rollout Configuration

## Overview

Two volunteer teams (~30 engineers) pilot the platform before org-wide rollout.

## Pilot Teams

### Team Alpha — Payments (15 engineers)

- **Repos:** `payments-team/payment-api`, `payments-team/checkout-service`
- **Stack:** Python, TypeScript
- **Agents enabled:** review, test, incident
- **Azure services:** `payment-api`, `checkout-service`

### Team Beta — Identity (15 engineers)

- **Repos:** `identity-team/user-api`
- **Stack:** Java, TypeScript
- **Agents enabled:** review, test
- **Azure services:** `user-api`

## Rollout Phases

| Phase | Weeks | Scope | Gate |
|-------|-------|-------|------|
| 0 | 1-4 | Foundation + pilot onboarding | API health, ingest complete |
| 1 | 5-10 | Review Agent (comment-only → blocking) | Senior acceptance > 60% |
| 2 | 8-14 | Test Agent (report → no-regression) | Changed-file coverage trending up |
| 3 | 12-18 | Incident Agent | MTTR < 30 min on pilot services |
| 4 | 18-52 | Org-wide opt-in → default-on | Executive KPIs met |

## Success Metrics

### Code Review (Team Alpha + Beta)

| Metric | Baseline | Target (month 3) | Target (month 6) |
|--------|----------|------------------|------------------|
| Median time-to-first-review | 2-3 days | < 30 min | < 10 min |
| Senior review hours/week | 100% | -25% | -40% |
| AI finding acceptance rate | n/a | > 60% | > 75% |

### Test Coverage

| Metric | Baseline | Target (month 6) | Target (month 9) |
|--------|----------|------------------|------------------|
| Changed-file coverage (median) | 40-50% | 65% | 80% |
| PRs with accepted generated tests | 0% | 40% | 60% |
| P1/P2 bugs per deploy | baseline | -15% | -30% |

### Incident Response (Team Alpha)

| Metric | Baseline | Target (month 3) | Target (month 6) |
|--------|----------|------------------|------------------|
| Mean time to hypothesized root cause | 2-3 hours | < 45 min | < 20 min |
| Mean time to correct owner pinged | unknown | < 20 min | < 10 min |
| Incidents with auto-surfaced runbook | 0% | 80% | 90% |

## Measurement

- **Review latency:** GitHub PR timestamps (opened → first review comment)
- **Coverage:** GitHub Actions coverage artifacts + Delivery AI reports
- **MTTR:** Azure Monitor alert fired → incident brief delivered (API trace timestamps)
- **Agent quality:** Thumbs up/down on PR comments; monthly prompt tuning

## Dashboard

Query agent metrics via `GET /metrics` on the Delivery AI API:

```bash
curl http://localhost:8080/metrics
```

Aggregate pilot KPIs weekly using `delivery-monitor` CLI:

```bash
delivery-monitor --trace-path mlops/traces/traces.jsonl
```

## Go/No-Go Criteria for Phase 4

- [ ] Both pilot teams report positive NPS (> 30)
- [ ] AI review acceptance rate > 70%
- [ ] No Sev1 incidents caused by agent actions
- [ ] Changed-file coverage median > 60%
- [ ] MTTR improvement > 50% on pilot services
