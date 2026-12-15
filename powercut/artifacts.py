"""On-disk run artifacts: one directory per campaign, never rewritten in place."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

RUNS = Path(os.environ.get("POWERCUT_HOME", Path.cwd() / ".powercut")) / "runs"
STATUS_ORDER = {"fail": 0, "unsupported": 1, "inconclusive": 2, "pass": 3}


def root() -> Path:
    RUNS.mkdir(parents=True, exist_ok=True)
    return RUNS


def _slug(text: str) -> str:
    keep = [c.lower() if c.isalnum() else "-" for c in text]
    slug = "".join(keep).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug[:32] or "run"


def new_run(target_name: str, kind: str, scenario: str, source: str) -> tuple[str, Path]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    digest = hashlib.sha256(source.encode()).hexdigest()[:6]
    run_id = f"{stamp}-{_slug(target_name)}-{_slug(scenario)}-{digest}"
    directory = root() / run_id
    suffix = 1
    while directory.exists():
        suffix += 1
        directory = root() / f"{run_id}-{suffix}"
    directory.mkdir(parents=True)
    return directory.name, directory


def write(run_dir: Path, name: str, payload) -> Path:
    path = Path(run_dir) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, (dict, list)):
        path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    else:
        path.write_text(str(payload), encoding="utf-8")
    return path


def read(run_dir: Path, name: str, default=None):
    path = Path(run_dir) / name
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def find(run_id: str) -> Path:
    direct = root() / run_id
    if direct.is_dir():
        return direct
    matches = sorted(p for p in root().glob(f"*{run_id}*") if p.is_dir())
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise FileNotFoundError(f"no run matches {run_id!r}")
    raise FileNotFoundError(
        f"{run_id!r} is ambiguous: {', '.join(p.name for p in matches[:5])}")


def index(limit: int | None = None) -> list[dict]:
    rows = []
    for directory in sorted(root().iterdir(), reverse=True):
        if not directory.is_dir():
            continue
        report = read(directory, "report.json")
        meta = read(directory, "meta.json", {})
        if report is None:
            continue
        rows.append({
            "run_id": directory.name,
            "target": (report.get("target") or {}).get("name"),
            "kind": (report.get("target") or {}).get("kind"),
            "scenario": (report.get("scenario") or {}).get("name"),
            "status": report.get("status"),
            "points": len(report.get("points") or []),
            "failures": len((report.get("summary") or {}).get("failures") or []),
            "created_at": (report.get("meta") or {}).get("created_at")
                          or meta.get("created_at"),
            "duration_s": (report.get("timing") or {}).get("total_s"),
            "source_sha256": (report.get("target") or {}).get("source_sha256"),
        })
        if limit and len(rows) >= limit:
            break
    return rows


def verdict(run_dir: Path) -> dict:
    """A compact, printable view of a report."""
    report = read(run_dir, "report.json") or {}
    summary = report.get("summary") or {}
    points = report.get("points") or []
    failures = [p for p in points if p.get("status") == "fail"]
    return {
        "run_id": run_dir.name,
        "status": report.get("status"),
        "detail": report.get("detail"),
        "target": report.get("target") or {},
        "scenario": report.get("scenario") or {},
        "counts": summary.get("counts") or {},
        "tested": summary.get("tested", len(points)),
        "failures": failures,
        "trace": report.get("trace") or [],
        "timing": report.get("timing") or {},
        "checks": report.get("checks") or {},
        "fault_model": report.get("fault_model") or {},
        "environment": report.get("environment") or {},
        "sandbox": report.get("sandbox") or {},
        "meta": report.get("meta") or {},
    }


def reproduce_command(run_dir: Path, point_id: str | None = None) -> str:
    command = f"powercut reproduce {run_dir.name}"
    return f"{command} --point {point_id}" if point_id else command


def prune(keep: int = 40) -> int:
    directories = [p for p in sorted(root().iterdir()) if p.is_dir()]
    removed = 0
    for directory in directories[:-keep] if len(directories) > keep else []:
        report = read(directory, "report.json") or {}
        if (report.get("summary") or {}).get("failures"):
            continue
        shutil.rmtree(directory, ignore_errors=True)
        removed += 1
    return removed
