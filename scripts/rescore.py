"""Re-score already-generated modules under other scenarios. Costs no inference.

The base-rate benchmark scores every generated module against one scenario. A
crash-safety verdict is only as strong as the workload that produced it, so this
script replays the saved sources under a different scenario (for example the
~30 KB `ledger`, which the target writes in several syscalls) and reports how many
modules change verdict. Anything that flips from pass to fail was a real defect
the smaller workload could not see.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from powercut import ui, verify
from powercut.sandbox import Sandbox
from powercut.verification.contracts import SCENARIOS


def candidates(root: Path) -> list[Path]:
    found: list[Path] = []
    for directory in sorted(root.glob("bench-*")):
        if not directory.is_dir():
            continue
        found.extend(sorted(directory.glob("*/generated.py")))
        found.extend(sorted(directory.glob("*/*/final.py")))
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", action="append", default=None,
                        help=f"scenario(s) to re-score under; default ledger "
                             f"(known: {', '.join(SCENARIOS)})")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=6.0)
    parser.add_argument("--budget", type=float, default=420.0)
    parser.add_argument("--sandbox", default="auto", choices=["auto", "docker", "local"])
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    scenarios = args.scenario or ["ledger"]
    root = Path.cwd() / ".powercut"
    files = candidates(root)
    if not files:
        print("no generated modules found under .powercut/bench-*")
        return 1
    sandbox = Sandbox(args.sandbox)
    rows: list[dict] = []
    started = time.perf_counter()
    print(ui.paint("POWERCUT re-score", "bold")
          + ui.paint(f" · {len(files)} modules × {len(scenarios)} scenarios", "grey"))
    for path in files:
        source = path.read_text(encoding="utf-8")
        label = path.parent.name
        for scenario in scenarios:
            try:
                campaign = verify.run_campaign(
                    source, name=label, kind="rescore", scenario=scenario,
                    repeats=args.repeats, timeout=args.timeout, budget=args.budget,
                    sandbox=sandbox)
                rows.append({"module": str(path.relative_to(root)), "scenario": scenario,
                             "status": campaign.status,
                             "failed_points": campaign.counts.get("fail", 0),
                             "boundaries": len(campaign.report.get("points") or []),
                             "functional": campaign.functional,
                             "run_id": campaign.run_id,
                             "detail": campaign.report.get("detail")})
            except Exception as exc:  # keep going: one bad module must not stop the sweep
                rows.append({"module": str(path.relative_to(root)), "scenario": scenario,
                             "status": "error", "detail": f"{type(exc).__name__}: {exc}"})
            print(f"  {label[:38]:<38} {scenario:<8} {ui.badge(rows[-1]['status'])} "
                  f"failed={rows[-1].get('failed_points', 0)}")

    payload = {"scenarios": scenarios, "modules": len(files), "rows": rows,
               "duration_s": round(time.perf_counter() - started, 1)}
    for scenario in scenarios:
        group = [r for r in rows if r["scenario"] == scenario]
        unsafe = [r for r in group if r["status"] == "fail"]
        payload.setdefault("summary", {})[scenario] = {
            "n": len(group), "unsafe": len(unsafe), "unsupported": sum(
                r["status"] in ("unsupported", "inconclusive") for r in group),
            "modules": [r["module"] for r in unsafe],
        }
    out = Path(args.out) if args.out else root / f"rescore-{'-'.join(scenarios)}.json"
    out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print()
    for scenario, block in payload["summary"].items():
        share = block["unsafe"] / block["n"] * 100 if block["n"] else 0
        print(ui.paint(f"{scenario}: {block['unsafe']}/{block['n']} modules unsafe "
                       f"({share:.0f}%)", "bold")
              + ui.paint(f" · {block['unsupported']} inconclusive or unsupported", "grey"))
    print(ui.paint(f"written to {out}", "grey"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
