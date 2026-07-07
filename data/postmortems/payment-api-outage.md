# Postmortem: Payment API Outage (2025-11-12)

## Summary

Payment processing failed for 23 minutes due to an expired TLS certificate on the upstream gateway.

## Timeline

- 14:02 UTC — Error rate alert fired on `payment-api`
- 14:08 UTC — On-call identified certificate expiry in dependency logs
- 14:25 UTC — Certificate renewed, service recovered

## Root Cause

Automated certificate renewal job failed silently; no alert on cert expiry.

## Action Items

- Add cert expiry monitoring alert (30-day warning)
- Add integration test for TLS handshake with upstream

## Services Affected

- payment-api
- checkout-service
