"""Bounded repair loop: counterexample → agent patch → independent re-verification.

The agent never receives write access to anything Powercut trusts. In ``oneshot``
mode it cannot read or write files at all; it returns text. Powercut writes that
text into a fresh candidate run, rebuilds the whole campaign from scratch, and
judges the candidate with the same oracle that judged the original — plus the
held-out scenario, which was never shown to the agent.
"""
from __future__ import annotations

import difflib
import json
import sys
import time
from pathlib import Path

from .. import artifacts, ui, verify
from ..sandbox import Sandbox
from ..verification.contracts import HELD_OUT
from . import feedback, nexus


def _diff(before: str, after: str, name: str) -> str:
    return "".join(difflib.unified_diff(
        before.splitlines(keepends=True), after.splitlines(keepends=True),
        fromfile=f"a/{name}", tofile=f"b/{name}"))


def _cost(telemetry: dict) -> float:
    value = telemetry.get("cost_usd")
    return float(value) if isinstance(value, (int, float)) else 0.0


def repair_run(args) -> int:
    run_dir = artifacts.find(args.run_id)
    report = artifacts.read(run_dir, "report.json") or {}
    target = report.get("target") or {}
    scenario = (report.get("scenario") or {}).get("name")
    source = (run_dir / "target" / "store.py").read_text(encoding="utf-8")
    failures = [p for p in report.get("points") or [] if p["status"] == "fail"]

    print(ui.paint("POWERCUT repair", "bold")
          + ui.paint(f" · {run_dir.name}", "grey"))
    print(ui.kv("agent", nexus.HARNESS + " through Fireworks Nexus (auto routing)"))
    print(ui.kv("mode", args.mode + (" · no tools, text only" if args.mode == "oneshot" else "")))
    print(ui.kv("evidence", f"{len(failures)} verified failure(s) · scenario "
                            f"{scenario} + held-out {HELD_OUT}"))

    if not failures and (report.get("checks") or {}).get("functional", {}).get("status") == "pass":
        print("\n" + ui.paint("nothing to repair: this run already satisfies the contract",
                              "green", "bold"))
        return 0

    ok, detail = nexus.available()
    if not ok:
        print(ui.paint(f"nexus unavailable: {detail}", "red"), file=sys.stderr)
        return 2

    repair_dir = run_dir / "repair"
    repair_dir.mkdir(exist_ok=True)
    history: list[dict] = []
    spent = 0.0
    outcome = {"verified": False, "iterations": 0, "spent_usd": 0.0,
               "model_reported": None, "candidates": []}
    box = Sandbox(args.sandbox)
    started = time.perf_counter()

    for iteration in range(1, args.iterations + 1):
        remaining = max(0.10, args.max_usd - spent)
        prompt = feedback.repair_request(report, source, history=history)
        directory = repair_dir / f"iteration-{iteration}"
        directory.mkdir(exist_ok=True)
        (directory / "prompt.md").write_text(prompt, encoding="utf-8")
        print(f"\n{ui.paint(f'iteration {iteration}', 'bold')} "
              f"{ui.paint(f'· budget ${remaining:.2f}', 'grey')}")
        reply = None
        for attempt in (1, 2):
            try:
                reply = nexus.ask(prompt, mode=args.mode, budget=remaining,
                                  evidence=directory / "agent-events.jsonl",
                                  workspace=directory if args.mode == "tools" else None)
                break
            except RuntimeError as exc:
                outcome["error"] = str(exc)
                print(ui.paint(f"  agent call failed (attempt {attempt}): {exc}", "red"))
                if attempt == 1:
                    time.sleep(3)
        if reply is None:
            break
        spent += _cost(reply["telemetry"])
        outcome["spent_usd"] = round(spent, 4)
        outcome["model_reported"] = reply["telemetry"].get("model_reported")
        telemetry = reply["telemetry"]
        print(f"  {ui.paint('agent', 'grey')} {telemetry.get('model_reported')} · "
              f"{telemetry.get('wall_s')}s · {telemetry.get('input_tokens')} in / "
              f"{telemetry.get('output_tokens')} out · ${_cost(telemetry):.3f}")

        try:
            candidate = nexus.extract_source(reply["text"])
            compile(candidate, "store.py", "exec")
        except (ValueError, SyntaxError) as exc:
            print(ui.paint(f"  unusable reply: {exc}", "yellow"))
            history.append({"iteration": iteration, "summary": {
                "status": "unusable", "failures": []}})
            outcome["candidates"].append({"iteration": iteration, "status": "unusable",
                                          "detail": str(exc)})
            continue

        (directory / "store.py").write_text(candidate, encoding="utf-8")
        (directory / "store.patch").write_text(_diff(source, candidate, "store.py"),
                                               encoding="utf-8")
        verify.write_json(directory / "agent.json", telemetry)

        # ---- independent verification, from scratch -------------------------
        print(f"  {ui.paint('verifying', 'grey')} public scenario + held-out")
        public = verify.run_campaign(candidate, name=target.get("name", "candidate"),
                                     kind="repair", scenario=scenario, repeats=args.repeats,
                                     timeout=args.timeout, budget=args.budget,
                                     sandbox=box, meta={"repair_of": run_dir.name,
                                                        "iteration": iteration})
        held = verify.run_campaign(candidate, name=target.get("name", "candidate"),
                                   kind="repair-heldout", scenario=HELD_OUT,
                                   repeats=args.repeats, timeout=args.timeout,
                                   budget=args.budget, sandbox=box,
                                   meta={"repair_of": run_dir.name, "iteration": iteration})
        summary = {"public": verify.bounded_summary(public.report),
                   "heldout": verify.bounded_summary(held.report)}
        summary["public"]["run_id"] = public.run_id
        summary["heldout"]["run_id"] = held.run_id
        verify.write_json(directory / "verification.json", summary)

        verified = public.status == "pass" and held.status == "pass"
        print(f"  {ui.badge(public.status)} public {ui.paint(public.run_id, 'grey')} · "
              f"{ui.badge(held.status)} held-out")
        outcome["candidates"].append({
            "iteration": iteration, "verified": verified,
            "public": {"run_id": public.run_id, "status": public.status,
                       "counts": public.counts},
            "heldout": {"run_id": held.run_id, "status": held.status,
                        "counts": held.counts},
            "source_sha256": verify_summary_sha(candidate),
            "cost_usd": round(_cost(telemetry), 4),
            "agent": {key: telemetry.get(key) for key in
                      ("model_reported", "input_tokens", "output_tokens",
                       "duration_api_ms", "wall_s", "turns")}
                     | {"models_observed": telemetry.get("models_observed") or {}},
        })
        history.append({"iteration": iteration, "summary": verify.bounded_summary(
            public.report if public.status != "pass" else held.report)})
        outcome["iterations"] = iteration
        if verified:
            outcome["verified"] = True
            break

    outcome["duration_s"] = round(time.perf_counter() - started, 2)
    outcome["spent_usd"] = round(spent, 4)
    verify.write_json(repair_dir / "summary.json", outcome)
    print()
    if outcome["verified"]:
        print(ui.paint("verified", "green", "bold")
              + f" · repair accepted after {outcome['iterations']} iteration(s) · "
              + f"${outcome['spent_usd']:.3f} of inference")
    else:
        print(ui.paint("not verified", "red", "bold")
              + " · the candidate did not satisfy the contract; the original failure stands")
        if outcome.get("error"):
            print(ui.paint(f"  {outcome['error']}", "yellow"))
    print(ui.kv("artifacts", str(repair_dir)))
    if args.json:
        print(json.dumps(outcome, indent=1))
    return 0 if outcome["verified"] else 1


def verify_summary_sha(source: str) -> str:
    import hashlib

    return hashlib.sha256(source.encode()).hexdigest()
