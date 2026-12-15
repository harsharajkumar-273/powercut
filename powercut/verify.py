"""One campaign = one recorded run. Shared by the CLI, the repair loop and the
benchmark, so every path produces identical, comparable artifacts."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, artifacts
from .sandbox import Sandbox


@dataclass(frozen=True)
class Campaign:
    run_id: str
    run_dir: Path
    report: dict
    status: str

    @property
    def failures(self) -> list[dict]:
        return [p for p in self.report.get("points") or [] if p["status"] == "fail"]

    @property
    def counts(self) -> dict:
        return (self.report.get("summary") or {}).get("counts") or {}

    @property
    def functional(self) -> bool:
        return (self.report.get("checks") or {}).get("functional", {}).get("status") == "pass"


def run_campaign(source: str, *, name: str, kind: str, scenario: str,
                 repeats: int = 2, timeout: float = 6.0, budget: float = 420.0,
                 sandbox: Sandbox | None = None, on_event=None,
                 point: str | None = None, meta: dict | None = None) -> Campaign:
    run_id, run_dir = artifacts.new_run(name, kind, scenario, source)
    (run_dir / "target").mkdir(parents=True, exist_ok=True)
    (run_dir / "target" / "store.py").write_text(source, encoding="utf-8")
    engine = run_dir / "engine"
    (engine / "target").mkdir(parents=True, exist_ok=True)
    (engine / "target" / "store.py").write_text(source, encoding="utf-8")

    job = {"run_id": run_id, "scenario": scenario, "repeats": repeats,
           "timeout": timeout, "name": name, "kind": kind}
    if point:
        job["only"] = point
    box = sandbox or Sandbox()
    report = box.run(engine, job, on_event=on_event, timeout=budget)
    report["meta"] = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": " ".join(sys.argv),
        "scenario": scenario,
        "repeats": repeats,
        "powercut_version": __version__,
        "reproduce": artifacts.reproduce_command(run_dir),
        **(meta or {}),
    }
    artifacts.write(run_dir, "report.json", report)
    return Campaign(run_id=run_id, run_dir=run_dir, report=report,
                    status=report.get("status") or "inconclusive")


def bounded_summary(report: dict, limit: int = 6) -> dict:
    """A compact report view: what a repair agent or a UI needs, nothing more."""
    checks = report.get("checks") or {}
    return {
        "status": report.get("status"),
        "detail": report.get("detail"),
        "functional": (checks.get("functional") or {}).get("status"),
        "acknowledged": (checks.get("acknowledged") or {}).get("status"),
        "boundaries": len(report.get("points") or []),
        "counts": (report.get("summary") or {}).get("counts") or {},
        "failures": [
            {
                "point_id": point["point_id"],
                "op": (point.get("event") or {}).get("op"),
                "path": (point.get("event") or {}).get("path"),
                "line": point.get("line"),
                "reason": point.get("reason"),
                "lost_records": point.get("lost_records") or [],
                "recovered": point.get("recovered"),
                "attempts": len(point.get("attempts") or []),
                "files": ((point.get("attempts") or [{}])[0]).get("files") or {},
            }
            for point in [p for p in report.get("points") or [] if p["status"] == "fail"][:limit]
        ],
        "unreached": [
            {"point_id": p["point_id"], "status": p["status"]}
            for p in report.get("points") or [] if p["status"] not in ("pass", "fail")
        ][:limit],
        "trace": report.get("trace") or [],
        "timing": report.get("timing") or {},
        "scenario": report.get("scenario") or {},
    }


def write_json(path: Path, payload) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return path
