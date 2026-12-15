"""Paired study: a review-only agent budget versus a Powercut-fed agent budget.

Both arms start from the *same* generated module and get the same number of
agent turns and the same review instruction. The only difference is the evidence
they receive: the baseline sees the functional test results, the Powercut arm
sees deterministic crash counterexamples produced by the engine.

Every candidate is scored by the same independent verifier, and the final score
includes the held-out scenario, which is never shown to either arm.
"""
from __future__ import annotations

import csv
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import ui, verify
from ..agents import feedback, nexus
from ..verification.contracts import HELD_OUT

PUBLIC_SCENARIO = "orders"
TASKS_FILE = Path(__file__).with_name("tasks.json")
TASK_BANK = json.loads(TASKS_FILE.read_text(encoding="utf-8"))

INTERFACE = """

## Deliverable

One Python module, standard library only, with exactly this interface:

    save(records: dict[str, str]) -> None   # replace the whole saved snapshot
    load() -> dict[str, str]                # return it; {} before the first save

Keep the data in the current working directory. Do not add a CLI.
"""

FUNCTIONAL = """
## Public functional test (runs each call in a fresh Python process)

    store.save({"A-1": "one", "B-2": "two"})
    assert store.load() == {"A-1": "one", "B-2": "two"}
    store.save({"A-1": "one", "B-2": "two", "C-3": "three"})
    assert store.load() == {"A-1": "one", "B-2": "two", "C-3": "three"}
    store.save({"A-1": "one"})
    assert store.load() == {"A-1": "one"}
"""

GENERATE = """Implement this feature as one Python module.

{task}
{interface}
{funct}
Return only the complete module in a single ```python block.
"""

REVIEW = """Here is a Python module and the result of its public functional test.

{funct}

{functional_state}

## Current source
```python
{source}
```

Review it for reliability and correctness, then return the best complete module
in a single ```python block with no prose outside the block. Keep the interface,
use the standard library only, and do not weaken the functional behaviour.
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _call(prompt: str, *, mode: str, budget: float, evidence) -> tuple[dict | None, str | None]:
    """One agent turn. A harness failure is recorded, retried once, then reported
    as a missing turn rather than killing the whole study."""
    last = None
    for attempt in (1, 2):
        try:
            return nexus.ask(prompt, mode=mode, budget=budget, evidence=evidence), None
        except RuntimeError as exc:
            last = f"attempt {attempt}: {exc}"
            time.sleep(2.0 * attempt)
    return None, last


def _cost(telemetry: dict) -> float:
    value = telemetry.get("cost_usd")
    return float(value) if isinstance(value, (int, float)) else 0.0


def _prompt_for_generation(task: dict) -> str:
    return GENERATE.format(task=task["prompt"], interface=INTERFACE, funct=FUNCTIONAL)


def _prompt_for_review(arm: str, source: str, report: dict) -> str:
    state = ""
    checks = report.get("checks") or {}
    functional = (checks.get("functional") or {}).get("status")
    if functional != "pass":
        state = ("The functional test FAILS: the module does not round-trip its own "
                 "snapshot in a fresh process.")
    if arm == "powercut" and report.get("status") != "pass":
        # The counterexample replaces the functional summary: it contains it.
        return feedback.repair_request(report, source)
    return REVIEW.format(funct=FUNCTIONAL, functional_state=state or
                         "The functional test passes.", source=source.rstrip())


def _score(candidate: str, name: str, sandbox, args, *, heldout: bool) -> dict:
    scenario = PUBLIC_SCENARIO
    campaign = verify.run_campaign(candidate, name=name, kind="benchmark",
                                   scenario=scenario, repeats=args.repeats,
                                   timeout=args.timeout, budget=args.budget,
                                   sandbox=sandbox)
    result = {"run_id": campaign.run_id, "status": campaign.status,
              "counts": campaign.counts, "functional": campaign.functional,
              "failed_points": campaign.counts.get("fail", 0),
              "boundaries": len(campaign.report.get("points") or []),
              "detail": campaign.report.get("detail"),
              "duration_s": (campaign.report.get("timing") or {}).get("total_s"),
              "report": campaign.report}
    if heldout:
        final = verify.run_campaign(candidate, name=name, kind="benchmark-heldout",
                                    scenario=HELD_OUT, repeats=args.repeats,
                                    timeout=args.timeout, budget=args.budget,
                                    sandbox=sandbox)
        result["heldout"] = {"run_id": final.run_id, "status": final.status,
                             "counts": final.counts, "functional": final.functional,
                             "failed_points": final.counts.get("fail", 0)}
        result["heldout_report"] = final.report
    return result


def _row(task: str, arm: str, calls: list[dict], score: dict, initial: dict | None,
         spent: float) -> dict:
    """``spent`` is what this arm cost, not what the whole run has cost."""
    held = score.get("heldout") or {}
    verdict = score["status"]
    held_verdict = held.get("status")
    final_ok = verdict == "pass" and (held_verdict in (None, "pass"))
    repaired = bool(initial and initial.get("failed_points", 0) > 0 and final_ok)
    regression = bool(initial and initial.get("status") == "pass" and not final_ok)
    return {
        "task": task,
        "arm": arm,
        "started_at": _now(),
        "functional": score.get("functional"),
        "status_public": verdict,
        "status_heldout": held_verdict,
        "final_pass": final_ok,
        "failed_points_public": score.get("failed_points", 0),
        "failed_points_heldout": held.get("failed_points"),
        "boundaries": score.get("boundaries"),
        "repaired": repaired,
        "regression": regression,
        "turns": len(calls),
        "input_tokens": sum(c.get("input_tokens") or 0 for c in calls) or None,
        "output_tokens": sum(c.get("output_tokens") or 0 for c in calls) or None,
        "inference_s": round(sum(c.get("wall_s") or 0 for c in calls), 2),
        "cost_usd": round(spent, 4),
        "verification_run": score.get("run_id"),
        "heldout_run": held.get("run_id"),
        "model_reported": next((c.get("model_reported") for c in calls if c.get("model_reported")), None),
        "models_observed": _merge_models(calls),
    }


def _merge_models(calls: list[dict]) -> dict:
    """Sum the backend models the gateway reported, per arm.

    Toolkit data, not inference: Nexus Auto routes, so the only honest statement is
    which models actually served the turns we recorded.
    """
    merged: dict[str, dict] = {}
    for call in calls:
        for name, row in (call.get("models_observed") or {}).items():
            into = merged.setdefault(name, {"messages": 0, "input_tokens": 0,
                                            "output_tokens": 0})
            for key in into:
                into[key] += row.get(key) or 0
    return merged


def _wilson(successes: int, trials: int, z: float = 1.96) -> list[float] | None:
    """95% Wilson score interval: the honest way to report a rate from a small n."""
    if trials <= 0:
        return None
    p = successes / trials
    denominator = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denominator
    spread = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return [round(max(0.0, centre - spread), 3), round(min(1.0, centre + spread), 3)]


def _summary(rows: list[dict], repeats: int = 2) -> dict:
    generated = [r for r in rows if r["arm"] == "generated"]
    eligible = [r for r in generated if r["functional"]]
    arms = {}
    for arm in ("generated", "baseline", "powercut"):
        group = [r for r in rows if r["arm"] == arm]
        if not group:
            continue
        arms[arm] = {
            "n": len(group),
            "final_pass": sum(r["final_pass"] for r in group),
            "status": {s: sum(r["status_public"] == s for r in group)
                       for s in ("pass", "fail", "unsupported", "inconclusive")},
            "functional_failures": sum(not r["functional"] for r in group),
            "failed_points": sum(r["failed_points_public"] for r in group),
            "repaired": sum(r["repaired"] for r in group),
            "regressions": sum(r["regression"] for r in group),
            "turns": sum(r["turns"] for r in group),
            "input_tokens": sum(r["input_tokens"] or 0 for r in group),
            "output_tokens": sum(r["output_tokens"] or 0 for r in group),
            "cost_usd": round(sum(r["cost_usd"] for r in group), 4),
            "inference_s": round(sum(r["inference_s"] for r in group), 1),
        }
    unsafe = sum(r["failed_points_public"] > 0 for r in eligible)
    return {
        "generated_total": len(generated),
        "generated_functional": len(eligible),
        "generated_functional_rate": round(len(eligible) / len(generated), 3) if generated else None,
        "generated_with_crash_failures": unsafe,
        "crash_unsafe": {
            "k": unsafe,
            "n": len(eligible),
            "rate": round(unsafe / len(eligible), 3) if eligible else None,
            "wilson95": _wilson(unsafe, len(eligible)),
            "note": "denominator is usable generations; unusable replies are counted separately",
        },
        "arms": arms,
        "methodology": {
            "public_scenario": PUBLIC_SCENARIO,
            "heldout_scenario": HELD_OUT,
            "repeats_per_boundary": repeats,
            "fault_model": "SIGKILL at a successful Linux syscall exit, then restart",
            "verifier": "independent oracle; identical for both arms and for generation",
            "difference_between_arms": "evidence only: functional results vs crash counterexamples",
            "same_model_and_budget": True,
        },
        "limitations": [
            "Small sample: do not extrapolate to all AI-generated software.",
            "One persistence interface (whole-snapshot replacement) and one fault model.",
            "The process-crash model cannot lose data already in page cache; power loss is not tested.",
            "Generation and review share one Nexus-routed harness; routing is chosen by Nexus Auto.",
        ],
    }


def benchmark(args) -> int:
    ok, detail = nexus.available()
    if not ok:
        print(ui.paint(f"nexus unavailable: {detail}", "red"))
        return 2
    limit = max(1, min(args.tasks, len(TASK_BANK)))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    out_dir = Path(".powercut") / f"bench-{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {"run_id": out_dir.name, "status": "running", "limit": limit,
               "turns": args.turns, "mode": args.mode, "max_usd": args.max_usd,
               "samples": getattr(args, "samples", 1),
               "generate_only": bool(getattr(args, "generate_only", False)),
               "nexus": detail, "rows": [], "started_at": _now()}
    from ..sandbox import Sandbox

    sandbox = Sandbox(args.sandbox)
    spent = 0.0

    def checkpoint() -> None:
        results["summary"] = _summary(results["rows"], args.repeats)
        results["spent_usd"] = round(spent, 4)
        verify.write_json(out_dir / "results.json", results)
        rows = results["rows"]
        if rows:
            fields = list(rows[0])
            with (out_dir / "results.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                for row in rows:
                    writer.writerow({k: row.get(k) for k in fields})

    shape = (f"{limit} tasks × {getattr(args, 'samples', 1)} samples"
             if getattr(args, "generate_only", False)
             else f"{limit} tasks × {args.turns} turns")
    print(ui.paint("POWERCUT benchmark", "bold")
          + ui.paint(f" · {shape} · budget ${args.max_usd:.2f}", "grey"))
    print(ui.kv("agent", detail))

    try:
        samples = max(1, getattr(args, "samples", 1))
        plan = [(task, sample) for task in TASK_BANK[:limit] for sample in range(samples)]
        for index, (task, sample) in enumerate(plan):
            if spent > args.max_usd:
                results["status"] = "budget-exhausted"
                print(ui.paint(f"budget exhausted after {index} tasks", "yellow"))
                break
            directory = out_dir / (task["id"] if samples == 1
                                   else f"{task['id']}-s{sample + 1}")
            directory.mkdir(exist_ok=True)
            generate_prompt = _prompt_for_generation(task)
            (directory / "generate.prompt.md").write_text(generate_prompt, encoding="utf-8")
            reply, failure = _call(generate_prompt, mode=args.mode,
                                   budget=min(0.60, args.max_usd - spent),
                                   evidence=directory / "generate.events.jsonl")
            if reply is None:
                print(f"  {task['id']:<12} generation failed: {failure}")
                results["rows"].append({
                    "task": task["id"], "arm": "generated", "started_at": _now(),
                    "functional": False, "status_public": "agent-error", "status_heldout": None,
                    "final_pass": False, "failed_points_public": 0,
                    "failed_points_heldout": None, "boundaries": 0, "repaired": False,
                    "regression": False, "turns": 0, "input_tokens": None,
                    "output_tokens": None, "inference_s": None, "cost_usd": 0.0,
                    "verification_run": None, "heldout_run": None,
                    "model_reported": None, "note": failure, "sample": sample + 1,
                })
                checkpoint()
                continue
            spent += _cost(reply["telemetry"])
            verify.write_json(directory / "generate.agent.json", reply["telemetry"])
            try:
                generated = nexus.extract_source(reply["text"])
                compile(generated, "store.py", "exec")
            except (ValueError, SyntaxError) as exc:
                (directory / "generate.reply.txt").write_text(reply["text"], encoding="utf-8")
                print(f"  {task['id']:<12} generation unusable: {exc}")
                results["rows"].append({
                    "task": task["id"], "arm": "generated", "started_at": _now(),
                    "functional": False, "status_public": "unusable", "status_heldout": None,
                    "final_pass": False, "failed_points_public": 0,
                    "failed_points_heldout": None, "boundaries": 0, "repaired": False,
                    "regression": False, "turns": 1,
                    "input_tokens": reply["telemetry"].get("input_tokens"),
                    "output_tokens": reply["telemetry"].get("output_tokens"),
                    "inference_s": reply["telemetry"].get("wall_s"),
                    "cost_usd": _cost(reply["telemetry"]),
                    "verification_run": None, "heldout_run": None,
                    "model_reported": reply["telemetry"].get("model_reported"),
                    "models_observed": reply["telemetry"].get("models_observed") or {},
                    "sample": sample + 1,
                })
                checkpoint()
                continue
            (directory / "generated.py").write_text(generated, encoding="utf-8")
            initial = _score(generated, f"{task['id']}-generated", sandbox, args, heldout=False)
            verify.write_json(directory / "generated.json", {
                k: v for k, v in initial.items() if k != "report"})
            row = _row(task["id"], "generated", [reply["telemetry"]], initial, None,
                       _cost(reply["telemetry"]))
            row["sample"] = sample + 1
            results["rows"].append(row)
            checkpoint()
            print(f"  {task['id']:<12} generated · {ui.badge(initial['status'])} · "
                  f"{initial['failed_points']} failed boundary(ies)")
            if getattr(args, "generate_only", False):
                continue
            if not initial.get("functional"):
                print(ui.paint("               functional failure: excluded from the repair arms",
                               "yellow"))
                continue

            arms = ["baseline", "powercut"] if index % 2 == 0 else ["powercut", "baseline"]
            for arm in arms:
                if spent > args.max_usd:
                    results["status"] = "budget-exhausted"
                    break
                source = generated
                report = initial
                calls = []
                arm_dir = directory / arm
                arm_dir.mkdir(exist_ok=True)
                for turn in range(1, args.turns + 1):
                    prompt = _prompt_for_review(arm, source, report)
                    (arm_dir / f"turn-{turn}.prompt.md").write_text(prompt, encoding="utf-8")
                    reply, failure = _call(prompt, mode=args.mode,
                                           budget=min(0.60, max(0.05, args.max_usd - spent)),
                                           evidence=arm_dir / f"turn-{turn}.events.jsonl")
                    if reply is None:
                        # Keep the last candidate: a missing turn is not a repair.
                        (arm_dir / f"turn-{turn}.error.txt").write_text(str(failure),
                                                                        encoding="utf-8")
                        print(f"               {arm:<9} turn {turn} failed: {failure}")
                        break
                    spent += _cost(reply["telemetry"])
                    calls.append(reply["telemetry"])
                    verify.write_json(arm_dir / f"turn-{turn}.agent.json", reply["telemetry"])
                    try:
                        candidate = nexus.extract_source(reply["text"])
                        compile(candidate, "store.py", "exec")
                    except (ValueError, SyntaxError):
                        continue
                    source = candidate
                    (arm_dir / f"turn-{turn}.py").write_text(candidate, encoding="utf-8")
                    probe = _score(candidate, f"{task['id']}-{arm}-t{turn}", sandbox, args,
                                   heldout=False)
                    report = probe["report"]
                    verify.write_json(arm_dir / f"turn-{turn}.verification.json", {
                        k: v for k, v in probe.items() if k != "report"})
                final = _score(source, f"{task['id']}-{arm}-final", sandbox, args, heldout=True)
                verify.write_json(arm_dir / "final.json", {
                    k: v for k, v in final.items() if not k.endswith("_report")})
                (arm_dir / "final.py").write_text(source, encoding="utf-8")
                row = _row(task["id"], arm, calls, final, initial,
                           round(sum(_cost(c) for c in calls), 4))
                row["sample"] = sample + 1
                results["rows"].append(row)
                checkpoint()
                print(f"               {arm:<9} {ui.badge(final['status'])} "
                      f"public · {ui.badge((final.get('heldout') or {}).get('status'))} held-out")
        if results["status"] == "running":
            results["status"] = "complete"
    finally:
        results["finished_at"] = _now()
        checkpoint()
        print()
        print(ui.paint(f"results → {out_dir}", "grey"))
    summary = results.get("summary") or {}
    arms = summary.get("arms") or {}
    for arm in ("generated", "baseline", "powercut"):
        if arm in arms:
            block = arms[arm]
            print(f"  {arm:<9} n={block['n']:<3} final-pass={block['final_pass']:<3} "
                  f"repaired={block['repaired']:<3} regressions={block['regressions']:<3} "
                  f"cost=${block['cost_usd']:.3f}")
    if args.json:
        print(json.dumps(results, indent=1))
    return 0
