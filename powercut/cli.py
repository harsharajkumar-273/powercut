"""Powercut command line. Every command here performs real work."""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from . import __version__, artifacts, ui
from .sandbox import Sandbox, SandboxError, docker_available, local_available

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "fixtures"
MANIFEST = FIXTURES / "manifest.json"
DEFAULT_SCENARIOS = ("orders", "shrink")


def manifest() -> list[dict]:
    if not MANIFEST.exists():
        return []
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Target:
    name: str
    kind: str
    path: Path
    label: str = ""
    expect: str | None = None

    @property
    def source(self) -> str:
        return self.path.read_text(encoding="utf-8")


def resolve_target(spec: str, kind: str | None = None) -> Target:
    candidate = Path(spec).expanduser()
    if candidate.is_dir():
        candidate = candidate / "store.py"
    if not candidate.exists():
        for base in (FIXTURES, REPO / "examples", Path.cwd() / "fixtures"):
            probe = base / spec / "store.py"
            if probe.exists():
                candidate = probe
                break
    if not candidate.exists():
        known = ", ".join(entry["name"] for entry in manifest())
        raise SystemExit(f"unknown target {spec!r}. Known fixtures and examples: {known}\n"
                         "Pass a path to a module that defines save(records) and load().")
    entry = next((e for e in manifest() if e["name"] == candidate.parent.name), None)
    inferred = kind or (entry["kind"] if entry else "project")
    return Target(name=entry["name"] if entry else candidate.parent.name,
                  kind=inferred, path=candidate.resolve(),
                  label=entry["label"] if entry else "",
                  expect=entry["expect"] if entry else None)


def _streamer(target: Target, scenario: str):
    def emit(event: dict) -> None:
        kind = event.get("event")
        if kind == "phase":
            print(paint_phase(event["phase"]), flush=True)
        elif kind == "trace":
            print(f"  {ui.paint('discovered', 'grey')} {event['count']} persistence "
                  f"boundaries · {event['overhead_ratio']:.1f}× one save", flush=True)
        elif kind == "point.result":
            lost = event.get("lost_records", 0)
            suffix = f" · {lost} records lost" if lost else ""
            print("  " + ui.badge(event["status"]) + " "
                  + ui.paint(event["point_id"], "grey")
                  + ui.paint(suffix, "red" if lost else "grey"), flush=True)

    return emit


def paint_phase(name: str) -> str:
    labels = {"seed": "committing the initial state",
              "functional": "running the operation uninterrupted",
              "discovery": "discovering persistence boundaries",
              "crash": "interrupting every boundary"}
    return ui.paint(f"▸ {labels.get(name, name)}", "bold")


def campaign_command(args, target: Target, scenario: str):
    from . import verify

    if not getattr(args, "quiet", False):
        print(f"\n{ui.paint('POWERCUT', 'bold')} {ui.paint(target.name, 'cyan')} · "
              f"scenario {scenario} · {ui.paint(target.kind, 'grey')}")
    sandbox = Sandbox(args.sandbox, rebuild=getattr(args, "rebuild", False))
    campaign = verify.run_campaign(
        target.source, name=target.name, kind=target.kind, scenario=scenario,
        repeats=args.repeats, timeout=args.timeout, budget=args.budget,
        sandbox=sandbox, on_event=None if getattr(args, "quiet", False)
        else _streamer(target, scenario),
        point=getattr(args, "point", None))
    return campaign.run_dir, campaign.report


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cmd_scan(args) -> int:
    target = resolve_target(args.target, args.kind)
    scenarios = _all_scenarios() if args.all_scenarios else (args.scenario or ["orders"])
    worst = 0
    results = []
    for scenario in scenarios:
        run_dir, report = campaign_command(args, target, scenario)
        results.append((run_dir, report))
        if not args.quiet:
            print(ui.verdict_block(run_dir.name, report))
        worst = max(worst, _exit_code(report["status"]))
    if args.json:
        print(json.dumps([{"run_id": d.name, "report": r} for d, r in results], indent=1))
    return worst


def cmd_verify(args) -> int:
    args.quiet = True
    target = resolve_target(args.target, args.kind)
    scenarios = args.scenario or ["orders"]
    codes = []
    for scenario in scenarios:
        run_dir, report = campaign_command(args, target, scenario)
        print(ui.verdict_block(run_dir.name, report))
        codes.append(_exit_code(report["status"]))
    code = max(codes) if codes else 2
    print(ui.paint("verified" if code == 0 else "not verified",
                   "green" if code == 0 else "red", "bold")
          + ui.paint(f" · {len(codes)} campaign(s)", "grey"))
    return code


def cmd_suite(args) -> int:
    """Run every curated fixture and check the outcome against its expectation."""
    entries = manifest()
    scenarios = args.scenario or list(DEFAULT_SCENARIOS)
    rows = []
    failures = 0
    print(ui.paint("POWERCUT control suite", "bold")
          + ui.paint(f" · {len(entries)} targets × {len(scenarios)} scenarios", "grey"))
    for entry in entries:
        for scenario in scenarios:
            target = resolve_target(entry["name"])
            run_dir, report = campaign_command(args, target, scenario)
            counts = (report.get("summary") or {}).get("counts") or {}
            expected = _expect(entry.get("expect"), scenario)
            verdict = report["status"]
            # "any" means the outcome is measured, not asserted: an expectation is
            # only stated where the fault model predicts it with certainty.
            if expected == "any":
                matched = None
            elif expected == "fail":
                matched = counts.get("fail", 0) > 0
            else:
                matched = verdict == "pass"
            failures += 1 if matched is False else 0
            rows.append((entry["name"], scenario, verdict, counts.get("fail", 0),
                         len(report.get("points") or []), matched, run_dir.name))
            label = ("measured" if matched is None
                     else "ok" if matched else "MISMATCH")
            colour = {"measured": "grey", "ok": "green", "MISMATCH": "red"}[label]
            print(f"  {ui.badge(verdict)} {entry['name']:<14} {scenario:<8} "
                  f"boundaries={len(report.get('points') or []):>3} "
                  f"failed={counts.get('fail', 0):>3} "
                  f"expected={expected:<5} "
                  + ui.paint(label, colour, "bold" if label == "MISMATCH" else ""))
    print()
    print(ui.paint(f"{len(rows) - failures}/{len(rows)} campaigns matched their "
                   f"independent expectation", "bold" if not failures else "red"))
    return 0 if not failures else 1


def _expect(expect, scenario: str) -> str:
    if isinstance(expect, dict):
        return expect.get(scenario, expect.get("default", "any"))
    return expect or "any"


def _all_scenarios() -> list[str]:
    from .verification.contracts import SCENARIOS

    return list(SCENARIOS)


def cmd_reproduce(args) -> int:
    run_dir = artifacts.find(args.run_id)
    report = artifacts.read(run_dir, "report.json") or {}
    target = Target(name=(report.get("target") or {}).get("name", run_dir.name),
                    kind=(report.get("target") or {}).get("kind", "fixture"),
                    path=run_dir / "target" / "store.py")
    scenario = (report.get("scenario") or {}).get("name")
    recorded = {p["point_id"]: p for p in report.get("points") or []}
    if args.point and args.point not in recorded:
        raise SystemExit(f"{args.point} is not a boundary of {run_dir.name}")
    args.point = args.point
    fresh_dir, fresh = campaign_command(args, target, scenario)
    replayed = {p["point_id"]: p["status"] for p in fresh.get("points") or []}
    lines = [f"recorded source sha256 {report.get('target', {}).get('source_sha256')}",
             f"replayed from {run_dir.name} → {fresh_dir.name}"]
    ok = True
    for point_id, was in recorded.items():
        if args.point and point_id != args.point:
            continue
        now = replayed.get(point_id)
        same = now == was["status"]
        ok = ok and same
        lines.append(f"  {point_id} recorded={was['status']} "
                     f"replayed={now or 'unreachable'} "
                     + ("reproduced" if same else "DIFFERENT"))
    for point_id in replayed:
        if point_id not in recorded:
            lines.append(f"  {point_id} replayed={replayed[point_id]} new since the recording")
    if args.point and args.point not in replayed:
        ok = False
        lines.append(f"  {args.point} was not reachable in the replay")
    print("\n".join(lines))
    print(ui.paint("deterministic" if ok else "not reproducible",
                   "green" if ok else "red", "bold"))
    return 0 if ok else 1


def cmd_report(args) -> int:
    run_dir = artifacts.find(args.run_id)
    view = artifacts.verdict(run_dir)
    if args.json:
        print(json.dumps(view, indent=1))
    else:
        report = artifacts.read(run_dir, "report.json") or {}
        print(ui.verdict_block(run_dir.name, report))
        if view["trace"]:
            print(ui.heading("persistence boundaries"))
            print(ui.timeline(view["trace"]))
            print()
        print(ui.kv("artifacts", str(run_dir)))
    return _exit_code(view["status"])


def cmd_routes(args) -> int:
    """Report which Fireworks models served the recorded Nexus calls."""
    from .agents import routing

    result = routing.report(Path(".").resolve())
    if args.json:
        print(json.dumps(result, indent=1))
        return 0 if result["models"] else 1
    print(routing.table(result))
    return 0 if result["models"] else 1


def cmd_runs(args) -> int:
    if args.prune is not None:
        summary = artifacts.prune(args.prune)
        print(ui.paint("pruned", "bold")
              + f" {len(summary['removed'])} run(s) to keep the newest {args.prune}"
              + ui.paint(f" · {len(summary['kept_as_evidence'])} kept as evidence", "yellow"))
    rows = artifacts.index(args.limit, include_internal=args.all)
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    if not rows:
        print(ui.notice("no runs yet. Try: powercut scan --target unsafe_json"))
        return 0
    print(ui.heading(f"{'run':<44} {'scenario':<10} {'status':<13} {'fail':>4} {'n':>4}"))
    for row in rows:
        print(f"{row['run_id'][:44]:<44} {str(row['scenario'])[:10]:<10} "
              f"{ui.badge(row['status'])} {row['failures']:>4} {row['points']:>4}")
    return 0


def cmd_doctor(args) -> int:
    checks: list[tuple[str, bool, str]] = []
    checks.append(("python", sys.version_info >= (3, 11),
                   platform.python_version() + ("" if sys.version_info >= (3, 11) else " (need 3.11+)")))
    docker_ok, docker_detail = docker_available()
    checks.append(("docker", docker_ok, docker_detail))
    local_ok, local_detail = local_available()
    checks.append(("local ptrace", local_ok, local_detail))
    checks.append(("fixtures", MANIFEST.exists(),
                   f"{len(manifest())} curated targets"))
    try:
        from .agents import nexus

        nexus_ok, nexus_detail = nexus.available()
    except Exception as exc:  # pragma: no cover - only when the module is broken
        nexus_ok, nexus_detail = False, f"{type(exc).__name__}: {exc}"
    checks.append(("nexus", nexus_ok, nexus_detail))
    free = shutil.disk_usage(REPO).free // (1 << 30)
    checks.append(("disk", free >= 2, f"{free} GiB free"))

    print(ui.paint("POWERCUT doctor", "bold") + ui.paint(f" · v{__version__}", "grey"))
    for name, ok, detail in checks:
        mark = ui.paint("ok  ", "green") if ok else ui.paint("warn", "yellow")
        print(f"  {mark} {name:<14}{detail}")
    required = [ok for name, ok, _ in checks if name in ("python", "fixtures")]
    required.append(docker_ok or local_ok)
    print()
    print(ui.paint("ready" if all(required) else "not ready",
                   "green" if all(required) else "red", "bold"))
    return 0 if all(required) else 1


def cmd_repair(args) -> int:
    from .agents.repair import repair_run

    return repair_run(args)


def cmd_benchmark(args) -> int:
    from .benchmark.runner import benchmark

    return benchmark(args)


def cmd_serve(args) -> int:
    from .api.app import serve

    return serve(args)


def cmd_selfcheck(args) -> int:
    from .selftest import run_selfcheck

    return run_selfcheck(args)


def _exit_code(status: str | None) -> int:
    return {"pass": 0, "fail": 1}.get(status or "", 2)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="powercut",
        description="Crash your persistence code before your users do.")
    parser.add_argument("--version", action="version", version=f"powercut {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(target_parser: argparse.ArgumentParser) -> None:
        target_parser.add_argument("--target", required=True,
                                   help="fixture name or path to a module defining save()/load()")
        target_parser.add_argument("--kind", default=None,
                                   choices=["fixture", "upstream-adapter", "generated", "project"])
        target_parser.add_argument("--scenario", action="append", default=None,
                                   help=f"contract scenario (default for scan: orders; "
                                        f"available: orders shrink unicode ledger heldout)")
        target_parser.add_argument("--all-scenarios", action="store_true")
        target_parser.add_argument("--repeats", type=int, default=2,
                                   help="attempts per boundary, to prove reproducibility")
        target_parser.add_argument("--sandbox", default="auto",
                                   choices=["auto", "docker", "local"])
        target_parser.add_argument("--rebuild", action="store_true",
                                   help="rebuild the engine image even if present")
        target_parser.add_argument("--timeout", type=float, default=6.0,
                                   help="seconds per traced child process")
        target_parser.add_argument("--budget", type=float, default=420.0,
                                   help="seconds for a whole campaign")
        target_parser.add_argument("--quiet", action="store_true")
        target_parser.add_argument("--json", action="store_true")

    scan = sub.add_parser("scan", help="discover persistence boundaries and crash each one")
    common(scan)
    scan.set_defaults(func=cmd_scan)

    verify = sub.add_parser("verify", help="scan and fail the command unless every boundary passes")
    common(verify)
    verify.set_defaults(func=cmd_verify)

    suite = sub.add_parser("suite", help="run the curated controls and check their expectations")
    suite.add_argument("--scenario", action="append", default=None)
    suite.add_argument("--repeats", type=int, default=2)
    suite.add_argument("--sandbox", default="auto", choices=["auto", "docker", "local"])
    suite.add_argument("--rebuild", action="store_true")
    suite.add_argument("--timeout", type=float, default=6.0)
    suite.add_argument("--budget", type=float, default=420.0)
    suite.add_argument("--quiet", action="store_true", default=True)
    suite.add_argument("--json", action="store_true")
    suite.set_defaults(func=cmd_suite)

    reproduce = sub.add_parser("reproduce", help="replay a recorded campaign or boundary")
    reproduce.add_argument("run_id")
    reproduce.add_argument("--point", default=None)
    reproduce.add_argument("--repeats", type=int, default=2)
    reproduce.add_argument("--sandbox", default="auto", choices=["auto", "docker", "local"])
    reproduce.add_argument("--rebuild", action="store_true")
    reproduce.add_argument("--timeout", type=float, default=6.0)
    reproduce.add_argument("--budget", type=float, default=420.0)
    reproduce.add_argument("--quiet", action="store_true")
    reproduce.set_defaults(func=cmd_reproduce)

    report = sub.add_parser("report", help="print a recorded run")
    report.add_argument("run_id")
    report.add_argument("--json", action="store_true")
    report.set_defaults(func=cmd_report)

    runs = sub.add_parser("runs", help="list recorded runs")
    runs.add_argument("--limit", type=int, default=20)
    runs.add_argument("--prune", type=int, default=None, metavar="N",
                      help="delete the oldest runs, keeping the newest N; runs with "
                           "reproducible failures or repair records are never deleted")
    runs.add_argument("--all", action="store_true",
                      help="include the campaigns recorded inside benchmarks")
    runs.add_argument("--json", action="store_true")
    runs.set_defaults(func=cmd_runs)

    routes = sub.add_parser("routes", help="which Fireworks models served the agent")
    routes.add_argument("--json", action="store_true")
    routes.set_defaults(func=cmd_routes)

    doctor = sub.add_parser("doctor", help="check the environment")
    doctor.set_defaults(func=cmd_doctor)

    repair = sub.add_parser("repair", help="let the Nexus agent repair a failing run")
    repair.add_argument("run_id")
    repair.add_argument("--iterations", type=int, default=2)
    repair.add_argument("--candidates", type=int, default=1,
                        help="patches requested in parallel per iteration; verified in "
                             "order, the first that passes public and held-out is kept")
    repair.add_argument("--max-usd", type=float, default=1.50)
    repair.add_argument("--mode", default="oneshot", choices=["oneshot", "tools"])
    repair.add_argument("--sandbox", default="auto", choices=["auto", "docker", "local"])
    repair.add_argument("--repeats", type=int, default=2)
    repair.add_argument("--timeout", type=float, default=6.0)
    repair.add_argument("--budget", type=float, default=420.0)
    repair.add_argument("--json", action="store_true")
    repair.set_defaults(func=cmd_repair, quiet=True, rebuild=False)

    bench = sub.add_parser("benchmark", help="paired baseline vs Powercut workflow study")
    bench.add_argument("--tasks", type=int, default=5)
    bench.add_argument("--turns", type=int, default=2)
    bench.add_argument("--samples", type=int, default=1,
                       help="independent generations per task")
    bench.add_argument("--generate-only", action="store_true",
                       help="only generate and score modules: measures the base rate "
                            "without spending inference on the repair arms")
    bench.add_argument("--max-usd", type=float, default=6.0)
    bench.add_argument("--mode", default="oneshot", choices=["oneshot", "tools"])
    bench.add_argument("--sandbox", default="auto", choices=["auto", "docker", "local"])
    bench.add_argument("--repeats", type=int, default=2)
    bench.add_argument("--timeout", type=float, default=6.0)
    bench.add_argument("--budget", type=float, default=420.0)
    bench.add_argument("--json", action="store_true")
    bench.set_defaults(func=cmd_benchmark, quiet=True, rebuild=False)

    serve = sub.add_parser("serve", help="run the dashboard API and UI")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--host", default="127.0.0.1")
    serve.set_defaults(func=cmd_serve, rebuild=False)

    check = sub.add_parser("selfcheck", help="verify the engine's own behaviour end to end")
    check.add_argument("--sandbox", default="auto", choices=["auto", "docker", "local"])
    check.add_argument("--rebuild", action="store_true")
    check.add_argument("--json", action="store_true")
    check.set_defaults(func=cmd_selfcheck)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "quiet"):
        args.quiet = False
    try:
        return args.func(args)
    except (SandboxError, FileNotFoundError) as exc:
        print(ui.paint(f"error: {exc}", "red"), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(ui.paint("interrupted", "yellow"), file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
