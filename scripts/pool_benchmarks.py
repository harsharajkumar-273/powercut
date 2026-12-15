"""Pool every benchmark run into one honest table.

Runs differ in shape (paired study, base-rate sweep, aborted runs), so the README
quotes a pooled figure. This script produces exactly that figure, with a Wilson
interval, so the number in the docs is reproducible rather than remembered.

    python scripts/pool_benchmarks.py [--json]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path.cwd() / ".powercut"


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n <= 0:
        return None
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, centre - spread), 3), round(min(1.0, centre + spread), 3)]


def _telemetry_cost(directory: Path, pattern: str) -> float | None:
    """Cost from the per-call telemetry files, which are authoritative.

    Early runs recorded the run's cumulative spend in each row; the telemetry
    written next to each call does not have that bug, so prefer it.
    """
    files = sorted(directory.glob(pattern))
    if not files:
        return None
    total = 0.0
    for path in files:
        try:
            value = json.loads(path.read_text()).get("cost_usd")
        except (ValueError, OSError):
            return None
        if not isinstance(value, (int, float)):
            return None
        total += float(value)
    return round(total, 4)


def _cost_of(run: Path, row: dict) -> float | None:
    if row["arm"] == "generated":
        suffix = "" if row.get("sample") in (None, 1) else f"-s{row['sample']}"
        directory = run / f"{row['task']}{suffix}"
        return _telemetry_cost(directory, "generate.agent.json")
    directory = run / row["task"] / row["arm"]
    return _telemetry_cost(directory, "turn-*.agent.json")


def main() -> int:
    runs = []
    for directory in sorted(ROOT.glob("bench-*")):
        results = directory / "results.json"
        if not results.exists():
            continue
        payload = json.loads(results.read_text())
        if payload.get("rows"):
            runs.append(payload)
    if not runs:
        print("no benchmark runs found")
        return 1

    generated = [row for run in runs for row in run["rows"] if row["arm"] == "generated"]
    usable = [r for r in generated if r["functional"]]
    unsafe = [r for r in usable if r["failed_points_public"] > 0]
    unusable = [r for r in generated if not r["functional"]]
    arms: dict[str, dict] = {}
    for run, row in ((run, row) for run in runs for row in run["rows"]
                     if row["arm"] != "generated"):
        block = arms.setdefault(row["arm"], {"n": 0, "pass": 0, "unsupported": 0,
                                             "fail": 0, "repaired": 0, "cost": 0.0})
        block["n"] += 1
        block[row["status_public"]] = block.get(row["status_public"], 0) + 1
        block["repaired"] += int(bool(row["repaired"]))
        measured = _cost_of(ROOT / run["run_id"], row)
        block["cost"] += measured if measured is not None else (row["cost_usd"] or 0.0)

    summary = {
        "benchmark_runs": len(runs),
        "generation_attempts": len(generated),
        "usable": len(usable),
        "unusable_replies": len(unusable),
        "crash_unsafe": {"k": len(unsafe), "n": len(usable),
                         "rate": round(len(unsafe) / len(usable), 3) if usable else None,
                         "wilson95": wilson(len(unsafe), len(usable))},
        "unsafe_modules": [{"task": r["task"], "sample": r.get("sample")} for r in unsafe],
        "arms": {name: {**block, "cost": round(block["cost"], 4)}
                 for name, block in arms.items()},
        "runs": [{"run": r["run_id"], "status": r["status"], "rows": len(r["rows"]),
                  "spent_usd": r.get("spent_usd")} for r in runs],
    }
    if "--json" in sys.argv:
        print(json.dumps(summary, indent=1))
        return 0

    print(f"pooled over {summary['benchmark_runs']} benchmark runs")
    print(f"  attempts {summary['generation_attempts']} · usable {summary['usable']} "
          f"· unusable replies {summary['unusable_replies']}")
    block = summary["crash_unsafe"]
    print(f"  crash-unsafe despite passing functional tests: {block['k']}/{block['n']} "
          f"= {block['rate']} (95% CI {block['wilson95']})")
    for module in summary["unsafe_modules"]:
        print(f"    - {module['task']} sample {module['sample']}")
    print("  arms (cost recomputed from per-call telemetry where available):")
    for name, arm in summary["arms"].items():
        print(f"    {name:<9} n={arm['n']:<3} pass={arm['pass']:<3} "
              f"unsupported={arm['unsupported']:<3} repaired={arm['repaired']:<3} "
              f"cost=${arm['cost']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
