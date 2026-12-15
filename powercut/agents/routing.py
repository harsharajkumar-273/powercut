"""Which Fireworks models actually served our Nexus calls.

Nexus Auto picks the backend per request, so there is exactly one honest source of
routing information: the model id the gateway stamps on every assistant message.
Every call Powercut makes can be recorded with its event stream, and this module
replays those streams. It spends no inference and infers no rationale.

Used by `powercut routes` and by `scripts/routing_report.py`.
"""
from __future__ import annotations

from pathlib import Path

from .nexus import _collect


def stream_paths(repo: Path) -> list[tuple[str, Path]]:
    """Every recorded event stream, labelled with what it was used for."""
    found: list[tuple[str, Path]] = []
    for path in sorted((repo / ".powercut/runs").glob("*/repair/iteration-*/agent-events.jsonl")):
        found.append(("repair", path))
    for path in sorted((repo / ".powercut").glob("bench-*/**/*events.jsonl")):
        found.append(("benchmark", path))
    for path in sorted((repo / "docs/nexus-development").glob("*/agent-events.jsonl")):
        found.append(("development", path))
    return found


def report(repo: Path) -> dict:
    """Aggregate served models, message share and cost across recorded calls."""
    models: dict[str, dict] = {}
    by_use: dict[str, dict] = {}
    calls = 0
    skipped = 0
    for use, path in stream_paths(repo):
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
            use_bucket = by_use.setdefault(use, {})
            use_bucket[name] = use_bucket.get(name, 0) + row["messages"]
            # The harness reports cost per requested alias, not per served model, so a
            # call served by several models is apportioned by message share and marked.
            # A stream that never reached a `result` event has no cost at all; its
            # messages still count, they just carry no money.
            known = costs.get(name)
            if known is None:
                alias_cost = telemetry.get("cost_usd")
                if alias_cost is None:
                    continue
                known = alias_cost * row["messages"] / total_msgs
            else:
                bucket["cost_known"] = True
            bucket["cost_usd"] += known

    total_msgs = sum(row["messages"] for row in models.values()) or 1
    return {
        "calls_scanned": calls,
        "calls_without_events": skipped,
        "messages": total_msgs,
        "models": {name: {**row, "share": round(row["messages"] / total_msgs, 4),
                          "cost_usd": round(row["cost_usd"], 4)}
                   for name, row in sorted(models.items(),
                                           key=lambda kv: -kv[1]["messages"])},
        "messages_by_use": by_use,
        "notes": [
            "Model ids are exactly what api.fireworks.ai reported per assistant message.",
            "Cost is the harness estimate; split by message share when a call's cost is "
            "reported per alias rather than per served model (marked cost_known: false).",
            "Nexus Auto decides routing; this report does not explain why it chose.",
        ],
    }


def table(result: dict) -> str:
    """Render the report for a terminal."""
    if not result["models"]:
        return "no recorded Nexus event streams found"
    lines = [f"{result['calls_scanned']} recorded calls, {result['messages']} messages, "
             f"{result['calls_without_events']} without usable events", ""]
    width = max(len(name) for name in result["models"]) + 2
    lines.append(f"{'served model':<{width}}{'msgs':>6}{'share':>8}{'calls':>7}{'cost usd':>10}")
    for name, row in result["models"].items():
        star = "" if row["cost_known"] else "*"
        lines.append(f"{name:<{width}}{row['messages']:>6}{100 * row['share']:>7.1f}%"
                     f"{row['calls']:>7}{row['cost_usd']:>9.3f}{star}")
    if any(not row["cost_known"] for row in result["models"].values()):
        lines += ["", "* cost apportioned by message share: the harness reports cost per "
                      "requested alias, not per served model."]
    if result["messages_by_use"]:
        lines += ["", "by use:"]
        for use, names in result["messages_by_use"].items():
            parts = ", ".join(f"{n} {c}" for n, c in sorted(names.items(), key=lambda kv: -kv[1]))
            lines.append(f"  {use:<12}{parts}")
    return "\n".join(lines)
