"""Turning a verified failure into a counterexample a coding agent can act on.

The prompt is assembled from the recorded evidence only: the operations captured
by the tracer, the state on disk at the crash boundary, and what two independent
restarts observed. Nothing here paraphrases a guess.
"""
from __future__ import annotations

import base64
import json

PRELUDE = """You are repairing a Python module that Powercut has already proven unsafe.

The module is a small local record store with exactly this public interface:

    save(records: dict[str, str]) -> None   # replace the whole saved snapshot
    load() -> dict[str, str]                # retrieve it; {} before the first save

## The guarantee Powercut verifies

The fault model is a process crash: the interpreter is SIGKILLed at a successful
Linux syscall boundary and the application is then restarted in fresh processes.
Page cache and device caches survive, so this is not a power-loss test.

After such an interruption the restarted application must observe EITHER the
complete snapshot that was committed before the operation OR the complete new
snapshot. It must never observe a partially written file, an unreadable file, a
stale suffix of an older snapshot, or a reset to empty. If save() returns
normally, the new snapshot must be what a restart observes.

Constraints: standard library only, no network, no threads, no subprocesses, and
do not change the public interface.
"""


def _files(point: dict) -> str:
    files = ((point.get("attempts") or [{}])[0]).get("files") or {}
    if not files:
        return ""
    lines = ["## Bytes on disk at the moment of the crash"]
    for name, encoded in files.items():
        try:
            raw = base64.b64decode(encoded)
        except (ValueError, TypeError):
            continue
        text = raw.decode("utf-8", errors="backslashreplace")
        shown = text if len(text) <= 600 else text[:600] + "…"
        lines.append(f"--- {name} ({len(raw)} bytes) ---")
        lines.append(shown)
    return "\n".join(lines) + "\n"


def _trace(report: dict) -> str:
    rows = ["## Persistence boundaries discovered (uninterrupted run)"]
    for event in (report.get("trace") or [])[:60]:
        line = f"L{event['line']}" if event.get("line") else "L?"
        extra = ""
        if event.get("bytes") is not None:
            extra = f", {event['bytes']} bytes"
        elif event.get("length") is not None:
            extra = f", length {event['length']}"
        rows.append(f"{event.get('index'):02d} {event['op']:<12} {line:<6} "
                    f"{event.get('path')}{extra}")
    return "\n".join(rows) + "\n"


def counterexample(report: dict, source: str, *, history: list[dict] | None = None,
                   scenario: str = "orders") -> str:
    checks = report.get("checks") or {}
    scenario_data = report.get("scenario") or {}
    failures = [p for p in report.get("points") or [] if p["status"] == "fail"]
    parts = [PRELUDE, f"\n## Scenario\n{scenario_data.get('notes', '')}\n"]

    functional = (checks.get("functional") or {}).get("status")
    if functional != "pass":
        parts.append("\n## Ordinary functional result\n"
                     f"The module does not even work without interruption: "
                     f"{(checks.get('functional') or {})}\n")

    parts.append(f"\n## Verified failures: {len(failures)} boundary/boundaries lost "
                 f"committed data\n")
    for point in failures[:4]:
        event = point.get("event") or {}
        lost = point.get("lost_records") or []
        parts.append(
            f"\n### {point['point_id']}\n"
            f"- interrupted with SIGKILL immediately after `{event.get('op')}` on "
            f"`{event.get('path')}` (source line {point.get('line')})\n"
            f"- expected after restart: the previous snapshot, or the complete new one\n"
            f"- observed after restart: {json.dumps(point.get('recovered'))}\n"
            f"- reason: {point.get('reason')}\n"
            f"- reproducible in {len(point.get('attempts') or [])} independent attempts\n")
        if lost:
            shown = ", ".join(lost[:12]) + (" …" if len(lost) > 12 else "")
            parts.append(f"- previously committed records no longer recoverable: {shown}\n")
        excerpt = _files(point)
        if excerpt:
            parts.append(excerpt)

    parts.append("\n" + _trace(report))

    for attempt in history or []:
        parts.append(f"\n## Previous repair attempt {attempt['iteration']} — still failing\n")
        summary = attempt.get("summary") or {}
        parts.append(f"- verification status: {summary.get('status')}\n")
        for failure in (summary.get("failures") or [])[:3]:
            parts.append(f"- {failure['point_id']}: after `{failure['op']}` on "
                         f"`{failure['path']}` line {failure['line']} → "
                         f"{failure['reason']}; lost {len(failure['lost_records'])} records\n")

    parts.append("\n## Current source\n```python\n" + source.rstrip() + "\n```\n")
    parts.append("\nReturn the complete corrected module in a single ```python block, "
                 "with no prose outside the block.\n")
    return "".join(parts)


def repair_request(report: dict, source: str, *, history: list[dict] | None = None) -> str:
    return counterexample(report, source, history=history)
