# Runbook: High Latency

## Symptoms

- P95 request latency exceeds SLO threshold
- User complaints about slow responses

## Immediate Actions

1. Open App Insights → Performance → Operations sorted by duration.
2. Check dependency calls (database, cache, external APIs).
3. Verify no recent config or feature flag changes.
4. Scale up instances if CPU/memory saturated.

## Common Root Causes

- Missing database index after migration
- Cache invalidation storm
- Downstream service degradation
