"""Pipeline registry for versioned agent promotion."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from eval.metrics import THRESHOLDS

DEFAULT_REGISTRY_PATH = Path("mlops/registry.json")

STATUS_CANDIDATE = "candidate"
STATUS_PRODUCTION = "production"
STATUS_ARCHIVED = "archived"


@dataclass
class PipelineConfig:
    version: str
    models: dict[str, str]
    agents: list[str] = field(default_factory=lambda: ["review", "test", "incident"])
    thresholds: dict[str, float] = field(default_factory=lambda: dict(THRESHOLDS))
    status: str = STATUS_CANDIDATE
    created_at: str = ""
    metrics: dict[str, float] = field(default_factory=dict)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PromotionError(RuntimeError):
    """Raised when a candidate fails the eval gate during promotion."""


class PipelineRegistry:
    def __init__(self, path: Path = DEFAULT_REGISTRY_PATH) -> None:
        self.path = path
        self._entries: list[PipelineConfig] = self._load()

    def _load(self) -> list[PipelineConfig]:
        if not self.path.exists():
            return []
        raw = json.loads(self.path.read_text())
        return [PipelineConfig(**entry) for entry in raw.get("pipelines", [])]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"pipelines": [entry.to_dict() for entry in self._entries]}
        self.path.write_text(json.dumps(payload, indent=2))

    def register(self, config: PipelineConfig) -> PipelineConfig:
        if any(entry.version == config.version for entry in self._entries):
            raise ValueError(f"Version already registered: {config.version}")
        if not config.created_at:
            config.created_at = datetime.now(timezone.utc).isoformat()
        self._entries.append(config)
        self._save()
        return config

    def get(self, version: str) -> PipelineConfig | None:
        for entry in self._entries:
            if entry.version == version:
                return entry
        return None

    def list(self) -> list[PipelineConfig]:
        return list(self._entries)

    def current(self) -> PipelineConfig | None:
        for entry in self._entries:
            if entry.status == STATUS_PRODUCTION:
                return entry
        return None

    def gate(self, version: str, report: dict[str, Any]) -> tuple[bool, list[str]]:
        config = self.get(version)
        if config is None:
            raise ValueError(f"Unknown version: {version}")
        metrics = report.get("metrics", {})
        failures: list[str] = []
        for name, threshold in config.thresholds.items():
            if name not in metrics:
                continue
            if name == "context_precision" and "faithfulness" not in metrics:
                continue
            if float(metrics[name]) < threshold:
                failures.append(f"{name}={float(metrics[name]):.3f} < {threshold:.3f}")
        return (not failures), failures

    def promote(self, version: str, report: dict[str, Any]) -> PipelineConfig:
        passed, failures = self.gate(version, report)
        if not passed:
            raise PromotionError(f"Eval gate failed for {version}: {'; '.join(failures)}")
        config = self.get(version)
        assert config is not None
        for entry in self._entries:
            if entry.status == STATUS_PRODUCTION:
                entry.status = STATUS_ARCHIVED
        config.status = STATUS_PRODUCTION
        config.metrics = {k: float(v) for k, v in report.get("metrics", {}).items()}
        self._save()
        return config


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline registry operations")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List registered pipelines")

    p_reg = sub.add_parser("register", help="Register a candidate pipeline")
    p_reg.add_argument("--version", required=True)
    p_reg.add_argument("--fast-model", default="qwen3:8b")
    p_reg.add_argument("--heavy-model", default="qwen3:14b")
    p_reg.add_argument("--notes", default="")

    p_prom = sub.add_parser("promote", help="Promote a candidate behind the eval gate")
    p_prom.add_argument("--version", required=True)
    p_prom.add_argument("--report", type=Path, required=True)

    args = parser.parse_args()
    registry = PipelineRegistry(args.registry)

    if args.command == "list":
        for entry in registry.list():
            marker = "*" if entry.status == STATUS_PRODUCTION else " "
            print(f"{marker} {entry.version:12} {entry.status:11} {entry.models}")
        return

    if args.command == "register":
        config = registry.register(
            PipelineConfig(
                version=args.version,
                models={"fast": args.fast_model, "heavy": args.heavy_model},
                notes=args.notes,
            )
        )
        print(f"registered {config.version} ({config.status})")
        return

    if args.command == "promote":
        report = json.loads(args.report.read_text())
        config = registry.promote(args.version, report)
        print(f"promoted {config.version} to {config.status}")


if __name__ == "__main__":
    main()
