# Runbook: Deploy Failure

## Symptoms

- CI deploy step fails
- Health checks fail after deploy
- Error rate spike within 15 minutes of deploy

## Immediate Actions

1. Check the latest deployment in Azure Portal and GitHub Deployments.
2. Review App Insights exceptions filtered to the last 30 minutes.
3. If error rate > 5%, initiate rollback to previous known-good version.
4. Notify `#incidents` channel with service name and deploy SHA.

## Escalation

- Sev2+: page platform on-call
- Auth/payment services: page security on-call

## Post-Incident

- File postmortem within 48 hours
- Add regression test for the failure path
