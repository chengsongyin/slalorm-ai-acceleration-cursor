"""Incident brief formatting."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agents.incident.correlator import CorrelatedIncident
from agents.incident.kusto import KustoQuery


@dataclass
class Hypothesis:
    cause: str
    confidence: float
    evidence: str = ""


@dataclass
class IncidentBrief:
    incident_id: str
    what_broke: str
    affected_services: list[str]
    when: str
    hypotheses: list[Hypothesis] = field(default_factory=list)
    evidence_queries: list[dict] = field(default_factory=list)
    runbook_steps: list[str] = field(default_factory=list)
    owner_team: str = ""
    owner_contact: str = ""
    suggested_actions: list[str] = field(default_factory=list)
    trace_id: str = ""
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "what_broke": self.what_broke,
            "affected_services": self.affected_services,
            "when": self.when,
            "hypotheses": [
                {"cause": h.cause, "confidence": h.confidence, "evidence": h.evidence}
                for h in self.hypotheses
            ],
            "evidence_queries": self.evidence_queries,
            "runbook_steps": self.runbook_steps,
            "owner_team": self.owner_team,
            "owner_contact": self.owner_contact,
            "suggested_actions": self.suggested_actions,
            "trace_id": self.trace_id,
            "confidence": self.confidence,
        }

    def to_markdown(self) -> str:
        lines = [
            f"# Incident Brief: {self.incident_id}",
            "",
            f"**What broke:** {self.what_broke}",
            f"**When:** {self.when}",
            f"**Affected services:** {', '.join(self.affected_services) or 'unknown'}",
            f"**Owner:** {self.owner_team} ({self.owner_contact})" if self.owner_team else "",
            "",
            "## Likely causes",
        ]
        for i, hyp in enumerate(self.hypotheses[:3], 1):
            lines.append(
                f"{i}. **{hyp.cause}** (confidence: {hyp.confidence:.0%}) — {hyp.evidence}"
            )

        if self.runbook_steps:
            lines.extend(["", "## Runbook steps"])
            for step in self.runbook_steps:
                lines.append(f"- {step}")

        if self.suggested_actions:
            lines.extend(["", "## Suggested actions"])
            for action in self.suggested_actions:
                lines.append(f"- {action}")

        if self.evidence_queries:
            lines.extend(["", "## Evidence queries"])
            for q in self.evidence_queries:
                lines.append(f"- **{q['name']}**: `{q['query'][:80]}...`")

        lines.extend(["", f"*Trace ID: `{self.trace_id}`*"])
        return "\n".join(line for line in lines if line is not None)


def build_brief(
    incident: CorrelatedIncident,
    *,
    queries: list[KustoQuery],
    runbook_steps: list[str],
    owner: dict[str, str],
    trace_id: str = "",
) -> IncidentBrief:
    primary = incident.alerts[0] if incident.alerts else None
    what = primary.alert_name if primary else "Unknown alert"
    when = incident.first_seen.isoformat() if incident.first_seen else "unknown"

    hypotheses: list[Hypothesis] = []
    if incident.deploy_events:
        hypotheses.append(
            Hypothesis(
                cause="Recent deployment introduced regression",
                confidence=0.75,
                evidence=f"{len(incident.deploy_events)} deploy event(s) in 2h window",
            )
        )
    if len(incident.services) > 1:
        hypotheses.append(
            Hypothesis(
                cause="Cross-service dependency failure",
                confidence=0.6,
                evidence=f"Multiple services affected: {', '.join(incident.services)}",
            )
        )
    hypotheses.append(
        Hypothesis(
            cause="Transient infrastructure issue",
            confidence=0.4,
            evidence="Default hypothesis when deploy correlation is weak",
        )
    )

    actions = ["Review App Insights exceptions and request traces"]
    if incident.deploy_events:
        actions.insert(0, "Consider rollback of most recent deployment")
    if primary and primary.severity.lower() in {"sev0", "sev1", "critical"}:
        actions.append("Escalate to platform on-call")

    return IncidentBrief(
        incident_id=incident.incident_id,
        what_broke=what,
        affected_services=incident.services,
        when=when,
        hypotheses=hypotheses[:3],
        evidence_queries=[
            {"name": q.name, "query": q.query, "description": q.description} for q in queries
        ],
        runbook_steps=runbook_steps,
        owner_team=owner.get("team", ""),
        owner_contact=owner.get("contact", ""),
        suggested_actions=actions,
        trace_id=trace_id,
        confidence=hypotheses[0].confidence if hypotheses else 0.5,
    )
