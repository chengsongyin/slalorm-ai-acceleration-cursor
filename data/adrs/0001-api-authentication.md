# ADR 0001: API Authentication Strategy

## Status

Accepted

## Context

All internal APIs must authenticate requests using JWTs issued by the corporate identity provider.

## Decision

- Use OAuth 2.0 client credentials for service-to-service calls.
- Validate JWT signature and `aud` claim at the API gateway.
- Never accept API keys in query parameters.

## Consequences

- All new services must register an OAuth client.
- Legacy API key auth is deprecated and must not appear in new code.
