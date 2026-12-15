"""Curate a small, redacted evidence bundle from recorded runs.

`.powercut/` is local and gitignored. This script copies the runs that prove the
claims in the README into `evidence/`, dropping bulk (per-attempt file dumps are
kept: they are the counterexample) and re-checking that no credential survived.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RUNS = Path.cwd() / ".powercut" / "runs"
OUT = REPO / "evidence"
SECRET = re.compile(r"(fw_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9\-_]{16,})")
# Absolute home-directory paths end up in recorded command lines; drop them.
HOME_PATH = re.compile(r"/(?:Users|home)/[^/\s]+")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _newest(match) -> list[Path]:
    runs = [p for p in RUNS.glob("*/report.json") if p.parent.is_dir()]
    picked = [p.parent for p in runs if match(_load(p))]
    return sorted(picked, reverse=True)


def _scrub(path: Path) -> None:
    if path.suffix not in {".json", ".jsonl", ".csv", ".md", ".txt", ".patch", ".py"}:
        return
    text = path.read_text(encoding="utf-8", errors="replace")
    scrubbed = HOME_PATH.sub("~", SECRET.sub("[redacted]", text))
    if scrubbed != text:
        path.write_text(scrubbed, encoding="utf-8")


def _copy_run(run: Path, name: str) -> dict:
    dest = OUT / "runs" / name
    dest.mkdir(parents=True, exist_ok=True)
    report = _load(run / "report.json")
    (dest / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (dest / "target.py").write_text((run / "target" / "store.py").read_text(encoding="utf-8"),
                                    encoding="utf-8")
    repair = run / "repair"
    if repair.is_dir():
        for item in repair.rglob("*"):
            if not item.is_file():
                continue
            relative = item.relative_to(run)
            target = dest / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
    return {
        "run": name,
        "source_run_id": run.name,
        "status": report.get("status"),
        "scenario": (report.get("scenario") or {}).get("name"),
        "boundaries": len(report.get("points") or []),
        "failures": len((report.get("summary") or {}).get("failures") or []),
        "target": (report.get("target") or {}).get("name"),
        "created_at": (report.get("meta") or {}).get("created_at"),
    }


def main() -> int:
    if not RUNS.is_dir():
        print(f"no runs in {RUNS}")
        return 1
    OUT.mkdir(exist_ok=True)
    bundle = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "runs": [], "benchmarks": []}

    wanted = {
        "unsafe_json-orders": lambda r: (r.get("target") or {}).get("name") == "unsafe_json"
        and (r.get("scenario") or {}).get("name") == "orders" and r.get("status") == "fail",
        "atomic_json-orders": lambda r: (r.get("target") or {}).get("name") == "atomic_json"
        and (r.get("scenario") or {}).get("name") == "orders" and r.get("status") == "pass",
        "sqlite-orders": lambda r: (r.get("target") or {}).get("name") == "sqlite_store"
        and (r.get("scenario") or {}).get("name") == "orders",
        "tinydb-shrink": lambda r: (r.get("target") or {}).get("name") == "tinydb"
        and (r.get("scenario") or {}).get("name") == "shrink",
        "tinydb-orders": lambda r: (r.get("target") or {}).get("name") == "tinydb"
        and (r.get("scenario") or {}).get("name") == "orders",
    }
    for name, predicate in wanted.items():
        found = _newest(predicate)
        if not found:
            print(f"  missing: {name}")
            continue
        # Prefer a run that has a repair directory when we ask for the unsafe case.
        if name == "unsafe_json-orders":
            with_repair = [r for r in found if (r / "repair" / "summary.json").exists()]
            found = with_repair or found
        bundle["runs"].append(_copy_run(found[0], name))

    for bench in sorted((Path.cwd() / ".powercut").glob("bench-*"), reverse=True):
        results = bench / "results.json"
        if not results.exists():
            continue
        payload = _load(results)
        if not (payload.get("rows") or []):
            continue
        dest = OUT / "benchmarks" / bench.name
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(results, dest / "results.json")
        if (bench / "results.csv").exists():
            shutil.copy2(bench / "results.csv", dest / "results.csv")
        bundle["benchmarks"].append({
            "run": bench.name, "status": payload.get("status"),
            "rows": len(payload.get("rows") or []),
            "spent_usd": payload.get("spent_usd"),
            "summary": payload.get("summary"),
        })

    for path in OUT.rglob("*"):
        if path.is_file():
            _scrub(path)

    leaked = []
    for path in OUT.rglob("*"):
        if path.is_file() and path.suffix in {".json", ".jsonl", ".py", ".md", ".txt", ".csv"}:
            text = path.read_text(encoding="utf-8", errors="replace")
            if SECRET.search(text) or HOME_PATH.search(text):
                leaked.append(str(path.relative_to(OUT)))
    bundle["credential_scan"] = {"clean": not leaked, "files": leaked,
                                 "checked": "credentials and absolute home paths"}
    (OUT / "index.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")

    print(f"evidence → {OUT}")
    for row in bundle["runs"]:
        print(f"  {row['run']:<22} {row['status']:<14} "
              f"{row['boundaries']} boundaries, {row['failures']} failing")
    for row in bundle["benchmarks"]:
        print(f"  {row['run']:<22} {row['status']:<14} {row['rows']} rows")
    print(f"credential scan clean: {not leaked}" + (f" — leaks: {leaked}" if leaked else ""))
    return 0 if not leaked else 1


if __name__ == "__main__":
    raise SystemExit(main())
