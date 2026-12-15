#!/usr/bin/env python3
"""Which Fireworks models actually served our Nexus calls?

Nexus Auto chooses the backend model per request and only the alias "auto" can be
requested, so there is exactly one honest source for routing: the model id the
gateway stamps on every assistant message in the harness event stream. Every call
Powercut makes saves that stream, so this report is a pure replay of already
recorded evidence -- it spends no inference and invents nothing.

    python scripts/routing_report.py            # table
    python scripts/routing_report.py --json     # machine readable

Reads:
    .powercut/runs/*/repair/iteration-*/agent-events.jsonl   repair loop calls
    .powercut/bench-*/events/*.jsonl                        benchmark calls
    docs/nexus-development/*/agent-events.jsonl             recorded dev tasks

Caveats printed with the numbers: cost per model is the harness's own estimate for
the calls that model served, and a call that never produced an assistant message
contributes nothing. Model ids are reported exactly as the gateway wrote them.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from powercut.agents.nexus import _collect  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def _sources() -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    for path in sorted((REPO / ".powercut/runs").glob("*/repair/iteration-*/agent-events.jsonl")):
        found.append(("repair", path))
    for path in sorted((REPO / ".powercut").glob("bench-*/**/*events.jsonl")):
        found.append(("benchmark", path))
    for path in sorted((REPO / "docs/nexus-development").glob("*/agent-events.jsonl")):
        found.append(("development", path))
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    models: dict[str, dict] = {}
    by_use: dict[str, dict] = {}
    calls = 0
    skipped = 0
    for use, path in _sources():
        try:
            stream = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            skipped += 1
            continue
        _, telemetry = _collect(stream)
        observed = telemetry.get("models_observed") or {}
        if not observed:
            skipped += 1
            continue
        calls += 1
        total_msgs = sum(row["messages"] for row in observed.values()) or 1
        usage = telemetry.get("model_usage") or {}
        costs = {name: (row or {}).get("costUSD") for name, row in usage.items()}
        for name, row in observed.items():
            bucket = models.setdefault(name, {"messages": 0, "input_tokens": 0,
                                              "output_tokens": 0, "calls": 0,
                                              "cost_usd": 0.0, "cost_known": False})
            bucket["messages"] += row["messages"]
            bucket["input_tokens"] += row["input_tokens"]
            bucket["output_tokens"] += row["output_tokens"]
            bucket["calls"] += 1
            # The harness reports cost per requested alias, not per served model, so a
            # multi-model call is apportioned by message share and labelled as such.
            known = costs.get(name)
            if known is None:
                alias_cost = telemetry.get("cost_usd")
                if alias_cost is None:
                    continue
                known = alias_cost * row["messages"] / total_msgs
            else:
                bucket["cost_known"] = True
            bucket["cost_usd"] += known
            use_bucket = by_use.setdefault(use, {})
            use_bucket[name] = use_bucket.get(name, 0) + row["messages"]

    report = {
        "calls_scanned": calls,
        "calls_without_events": skipped,
        "models": {name: {**row, "cost_usd": round(row["cost_usd"], 4)}
                   for name, row in sorted(models.items(),
                                           key=lambda kv: -kv[1]["messages"])},
        "messages_by_use": by_use,
        "notes": [
            "Model ids are exactly what api.fireworks.ai reported per assistant message.",
            "Cost is the harness estimate; split by message share when a call's cost is "
            "reported per alias rather than per served model.",
            "Nexus Auto decides routing; this report does not explain why it chose.",
        ],
    }
    if args.json:
        print(json.dumps(report, indent=1))
        return 0

    if not models:
        print("no recorded Nexus event streams found")
        return 1
    total_msgs = sum(row["messages"] for row in models.values()) or 1
    print(f"{calls} recorded calls, {skipped} without usable events\n")
    width = max(len(n) for n in models) + 2
    print(f"{'served model':<{width}}{'msgs':>6}{'share':>8}{'calls':>7}{'cost usd':>10}")
    for name, row in report["models"].items():
        starred = "" if row["cost_known"] else "*"
        print(f"{name:<{width}}{row['messages']:>6}"
              f"{100 * row['messages'] / total_msgs:>7.1f}%{row['calls']:>7}"
              f"{row['cost_usd']:>9.3f}{starred}")
    if any(not row["cost_known"] for row in models.values()):
        print("\n* cost apportioned by message share: the harness reports cost per "
              "requested alias, not per served model.")
    print("\nby use:")
    for use, names in report["messages_by_use"].items():
        parts = ", ".join(f"{n} {c}" for n, c in sorted(names.items(), key=lambda kv: -kv[1]))
        print(f"  {use:<12}{parts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
