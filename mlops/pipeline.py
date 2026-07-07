"""End-to-end MLOps pipeline: ingest -> eval -> gate -> promote."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from mlops.registry import PipelineConfig, PipelineRegistry, PromotionError

IngestFn = Callable[[Path, bool], int]
EvalFn = Callable[[Path], dict[str, Any]]

STATUS_OK = "ok"
STATUS_SKIPPED = "skipped"
STATUS_FAILED = "failed"


@dataclass
class StageResult:
    name: str
    status: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineRun:
    version: str
    stages: list[StageResult] = field(default_factory=list)
    promoted: bool = False

    @property
    def passed(self) -> bool:
        return all(stage.status != STATUS_FAILED for stage in self.stages)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "promoted": self.promoted,
            "passed": self.passed,
            "stages": [asdict(stage) for stage in self.stages],
        }


def _default_ingest(data_dir: Path, recreate: bool) -> int:
    from knowledge.ingest import ingest_directory

    return ingest_directory(data_dir, recreate=recreate)


def _default_eval(golden_path: Path) -> dict[str, Any]:
    from eval.runner import run_eval

    return run_eval(golden_path)


def run_pipeline(
    *,
    version: str,
    golden_path: Path,
    models: dict[str, str] | None = None,
    data_dir: Path | None = None,
    registry: PipelineRegistry | None = None,
    ingest_fn: IngestFn | None = None,
    eval_fn: EvalFn | None = None,
) -> PipelineRun:
    registry = registry or PipelineRegistry()
    ingest_fn = ingest_fn or _default_ingest
    eval_fn = eval_fn or _default_eval
    models = models or {"fast": "qwen3:8b", "heavy": "qwen3:14b"}
    run = PipelineRun(version=version)

    if registry.get(version) is None:
        registry.register(PipelineConfig(version=version, models=models))
    run.stages.append(StageResult("register", STATUS_OK, {"version": version}))

    if data_dir is not None:
        try:
            count = ingest_fn(data_dir, True)
            run.stages.append(StageResult("ingest", STATUS_OK, {"chunks": count}))
        except Exception as exc:  # noqa: BLE001
            run.stages.append(StageResult("ingest", STATUS_FAILED, {"error": str(exc)}))
            return run
    else:
        run.stages.append(StageResult("ingest", STATUS_SKIPPED))

    try:
        report = eval_fn(golden_path)
        run.stages.append(StageResult("eval", STATUS_OK, {"metrics": report.get("metrics", {})}))
    except Exception as exc:  # noqa: BLE001
        run.stages.append(StageResult("eval", STATUS_FAILED, {"error": str(exc)}))
        return run

    try:
        config = registry.promote(version, report)
        run.promoted = True
        run.stages.append(
            StageResult("promote", STATUS_OK, {"status": config.status, "metrics": config.metrics})
        )
    except PromotionError as exc:
        run.stages.append(StageResult("promote", STATUS_FAILED, {"error": str(exc)}))

    return run


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    parser = argparse.ArgumentParser(description="Run the end-to-end MLOps pipeline")
    parser.add_argument("--version", required=True)
    parser.add_argument("--golden", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--fast-model", default="qwen3:8b")
    parser.add_argument("--heavy-model", default="qwen3:14b")
    args = parser.parse_args()

    run = run_pipeline(
        version=args.version,
        golden_path=args.golden,
        data_dir=args.data_dir,
        models={"fast": args.fast_model, "heavy": args.heavy_model},
    )
    print(json.dumps(run.to_dict(), indent=2))
    if not run.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
