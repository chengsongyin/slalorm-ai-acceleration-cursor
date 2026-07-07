# Platform Overview

## Summary

The delivery platform serves engineering teams through a unified API gateway and specialized AI agents for code review, test coverage, and incident response.

## Core Services

### API Gateway

Terminates TLS, validates webhooks, and routes events to the appropriate agent.

### Knowledge Service

Stores document chunks in Qdrant with `bge-large-en-v1.5` embeddings. Agents retrieve ADRs, runbooks, coding standards, and ownership data for context-aware decisions.

### Review Agent

Analyzes PR diffs before human reviewers, posting structured findings and risk labels to GitHub.

### Test Agent

Computes changed-file coverage and generates tests matching repo conventions.

### Incident Agent

Correlates Azure Monitor alerts with deploy events and App Insights telemetry to produce incident briefs with owner routing.

## Request Flow

1. GitHub PR webhook triggers Review Agent.
2. GitHub Actions uploads coverage to Test Agent.
3. Azure Monitor alert triggers Incident Agent.
4. All agents share the knowledge service and policy engine.
