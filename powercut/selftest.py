"""Self-check: does the engine still detect a known-bad module and clear a
known-good one? Runs the real campaign path, so CI can gate on it."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import ui, verify
from .sandbox import Sandbox, SandboxError
from .verification.contracts import contract_for
from .verification.oracle import evaluate

REPO = Path(__file__).resolve().parent.parent


def _oracle_checks() -> list[tuple[str, bool, str]]:
    contract = contract_for("orders")
    checks = []

    good = evaluate(contract, [contract.old, contract.old])
    checks.append(("oracle accepts the committed state", good["status"] == "pass", ""))

    torn = dict(contract.new)
    torn.pop("ORD-102")
    bad = evaluate(contract, [torn, torn])
    checks.append(("oracle rejects a torn snapshot", bad["status"] == "fail",
                   ",".join(bad["lost_records"])))

    gone = evaluate(contract, [None, None])
    checks.append(("oracle reports total loss as total loss",
                   gone["status"] == "fail" and gone["lost_records"] == sorted(contract.protected),
                   f"{len(gone['lost_records'])} records"))

    unstable = evaluate(contract, [contract.old, contract.new])
    checks.append(("oracle rejects disagreeing restarts", unstable["status"] == "fail", ""))
    return checks


def run_selfcheck(args) -> int:
    started = time.perf_counter()
    results: list[dict] = []
    checks = _oracle_checks()
    for name, ok, detail in checks:
        results.append({"check": name, "ok": ok, "detail": detail})

    try:
        sandbox = Sandbox(args.sandbox, rebuild=getattr(args, "rebuild", False))
    except SandboxError as exc:
        results.append({"check": "sandbox", "ok": False, "detail": str(exc)})
        _print(results, time.perf_counter() - started, args)
        return 2
    results.append({"check": "sandbox", "ok": True, "detail": sandbox.detail})

    def campaign(name: str, kind: str, scenario: str):
        path = REPO / "fixtures" / name / "store.py"
        return verify.run_campaign(path.read_text(encoding="utf-8"), name=name, kind=kind,
                                   scenario=scenario, repeats=2, timeout=6.0,
                                   budget=300.0, sandbox=sandbox)

    try:
        unsafe = campaign("unsafe_json", "fixture", "orders")
        failed = [p for p in unsafe.report.get("points") or [] if p["status"] == "fail"]
        results.append({
            "check": "finds the data-loss boundary in the unsafe writer",
            "ok": bool(failed) and bool(failed[0].get("lost_records")),
            "detail": (f"{len(failed)} failing boundary, "
                       f"{len(failed[0]['lost_records']) if failed else 0} records lost"),
        })
        atomic = campaign("atomic_json", "fixture", "orders")
        results.append({"check": "clears the atomic replacement control",
                        "ok": atomic.status == "pass",
                        "detail": f"{len(atomic.report.get('points') or [])} boundaries"})
        slow = (atomic.report.get("timing") or {}).get("overhead_ratio")
        results.append({"check": "measures instrumentation overhead", "ok": bool(slow),
                        "detail": f"{slow}× one save"})

        if failed:
            point = failed[0]["point_id"]
            replay = verify.run_campaign(
                (unsafe.run_dir / "target" / "store.py").read_text(encoding="utf-8"),
                name="unsafe_json", kind="fixture", scenario="orders", repeats=2,
                timeout=6.0, budget=300.0, sandbox=sandbox, point=point)
            same = [p for p in replay.report.get("points") or [] if p["point_id"] == point]
            results.append({
                "check": "replays the failure deterministically",
                "ok": bool(same) and same[0]["status"] == "fail",
                "detail": point,
            })
            results.append({"check": "records a reproduction command",
                            "ok": bool((unsafe.report.get("meta") or {}).get("reproduce")),
                            "detail": (unsafe.report.get("meta") or {}).get("reproduce", "")})
    except (SandboxError, OSError) as exc:
        results.append({"check": "engine campaign", "ok": False, "detail": str(exc)})

    _print(results, time.perf_counter() - started, args)
    return 0 if all(row["ok"] for row in results) else 1


def _print(results: list[dict], elapsed: float, args) -> None:
    if getattr(args, "json", False):
        print(json.dumps({"checks": results, "duration_s": round(elapsed, 2)}, indent=1))
        return
    print(ui.paint("POWERCUT self-check", "bold"))
    for row in results:
        mark = ui.paint("ok  ", "green") if row["ok"] else ui.paint("FAIL", "red", "bold")
        print(f"  {mark} {row['check']:<56} {ui.paint(row['detail'], 'grey')}")
    passed = sum(row["ok"] for row in results)
    print()
    print(ui.paint(f"{passed}/{len(results)} checks passed", "bold")
          + ui.paint(f" · {elapsed:.1f}s", "grey"))
