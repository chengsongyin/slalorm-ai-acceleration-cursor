"""Lightweight run tracing for delivery agents."""

from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_TRACE_PATH = Path("mlops/traces/traces.jsonl")


@dataclass
class Span:
    name: str
    duration_ms: float
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class Trace:
    trace_id: str
    agent: str
    event: str
    created_at: str
    spans: list[Span] = field(default_factory=list)
    output: str = ""
    model: str = ""
    tier: str = ""
    risk_tier: str = ""
    confidence: float = 0.0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "agent": self.agent,
            "event": self.event,
            "created_at": self.created_at,
            "spans": [asdict(span) for span in self.spans],
            "output": self.output,
            "model": self.model,
            "tier": self.tier,
            "risk_tier": self.risk_tier,
            "confidence": self.confidence,
            "error": self.error,
        }

    @property
    def duration_ms(self) -> float:
        return sum(span.duration_ms for span in self.spans)


class Tracer:
    """Collects spans for a single agent run and persists the resulting trace."""

    def __init__(
        self,
        agent: str,
        event: str,
        *,
        sink: Path | None = DEFAULT_TRACE_PATH,
    ) -> None:
        self.sink = sink
        self.trace = Trace(
            trace_id=uuid.uuid4().hex[:12],
            agent=agent,
            event=event,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    @contextmanager
    def span(self, name: str, **metadata: Any) -> Iterator[Span]:
        span = Span(name=name, duration_ms=0.0, metadata=dict(metadata))
        start = time.perf_counter()
        try:
            yield span
        except Exception as exc:  # noqa: BLE001
            span.error = f"{type(exc).__name__}: {exc}"
            self.trace.error = span.error
            raise
        finally:
            span.duration_ms = round((time.perf_counter() - start) * 1000, 3)
            self.trace.spans.append(span)

    def finish(
        self,
        *,
        output: str = "",
        model: str = "",
        tier: str = "",
        risk_tier: str = "",
        confidence: float = 0.0,
    ) -> Trace:
        self.trace.output = output
        self.trace.model = model
        self.trace.tier = tier
        self.trace.risk_tier = risk_tier
        self.trace.confidence = confidence
        if self.sink is not None:
            self._write(self.trace)
        return self.trace

    def _write(self, trace: Trace) -> None:
        self.sink.parent.mkdir(parents=True, exist_ok=True)
        with self.sink.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(trace.to_dict()) + "\n")


def load_traces(path: Path = DEFAULT_TRACE_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    traces: list[dict[str, Any]] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            traces.append(json.loads(line))
    return traces
