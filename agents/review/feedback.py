"""Feedback loop — capture human verdicts on AI review findings."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_FEEDBACK_PATH = Path("mlops/feedback/review_feedback.jsonl")


@dataclass
class ReviewFeedback:
    feedback_id: str
    trace_id: str
    pr: str
    finding_id: str
    dimension: str
    verdict: str
    reviewer: str = ""
    created_at: str = ""
    message: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.created_at:
            self.created_at = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LearningStore:
    """Append-only JSONL store for review feedback."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DEFAULT_FEEDBACK_PATH

    def append(self, feedback: ReviewFeedback) -> ReviewFeedback:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(feedback.to_dict()) + "\n")
        return feedback

    def load_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        records: list[dict[str, Any]] = []
        for line in self.path.read_text().splitlines():
            line = line.strip()
            if line:
                records.append(json.loads(line))
        return records

    def acceptance_rate(self) -> float:
        records = self.load_all()
        if not records:
            return 0.0
        accepted = sum(1 for r in records if r.get("verdict") == "accepted")
        return round(accepted / len(records), 3)


class FeedbackCollector:
    """Collect and persist review feedback events."""

    def __init__(self, store: LearningStore | None = None) -> None:
        self.store = store or LearningStore()

    def record(
        self,
        *,
        trace_id: str,
        pr: str,
        finding_id: str,
        dimension: str,
        verdict: str,
        reviewer: str = "",
        message: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> ReviewFeedback:
        feedback = ReviewFeedback(
            feedback_id=uuid.uuid4().hex[:12],
            trace_id=trace_id,
            pr=pr,
            finding_id=finding_id,
            dimension=dimension,
            verdict=verdict,
            reviewer=reviewer,
            message=message,
            metadata=metadata or {},
        )
        return self.store.append(feedback)

    def record_reaction(
        self,
        *,
        trace_id: str,
        pr: str,
        reaction: str,
        reviewer: str,
        comment_body: str = "",
    ) -> ReviewFeedback | None:
        """Map GitHub reactions (+1/-1) to accepted/rejected verdicts."""
        mapping = {
            "+1": "accepted",
            "thumbs_up": "accepted",
            "heart": "accepted",
            "-1": "rejected",
            "thumbs_down": "rejected",
        }
        verdict = mapping.get(reaction.lower())
        if verdict is None:
            return None
        return self.record(
            trace_id=trace_id,
            pr=pr,
            finding_id="review-comment",
            dimension="overall",
            verdict=verdict,
            reviewer=reviewer,
            message=comment_body[:500],
        )
