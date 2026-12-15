"""Terminal presentation. Deliberately plain: no dependency, no decoration."""
from __future__ import annotations

import json
import os
import sys

_ENABLED = (sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
            and os.environ.get("TERM") != "dumb")

_CODES = {
    "dim": "2", "bold": "1", "italic": "3",
    "red": "31", "green": "32", "yellow": "33", "blue": "34",
    "magenta": "35", "cyan": "36", "grey": "90",
}
_MARK = {"pass": "PASS", "fail": "FAIL", "unsupported": "UNSUPPORTED",
         "inconclusive": "INCONCLUSIVE", "error": "ERROR"}
_COLOR = {"pass": "green", "fail": "red", "unsupported": "yellow", "inconclusive": "yellow"}


def paint(text: str, *styles: str) -> str:
    if not _ENABLED or not styles:
        return str(text)
    codes = ";".join(_CODES.get(style, style) for style in styles)
    return f"\033[{codes}m{text}\033[0m"


def badge(status: str | None) -> str:
    label = _MARK.get(status or "", (status or "?").upper())
    return paint(f"{label:^12}", _COLOR.get(status or "", "grey"), "bold")


def rule(width: int = 78) -> str:
    return paint("─" * width, "grey")


def heading(text: str) -> str:
    return paint(text, "bold")


def kv(label: str, value, width: int = 22) -> str:
    return f"{paint(label.ljust(width), 'grey')}{value}"


def _short(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[: limit - 1] + "…"


def timeline(trace: list[dict], limit: int = 40) -> str:
    rows = []
    for event in trace[:limit]:
        line = f"L{event['line']}" if event.get("line") else "L?"
        detail = event.get("path", "")
        if event.get("src"):
            detail = f"{event['src']} → {detail}"
        extra = ""
        if event.get("bytes") is not None:
            extra = f"{event['bytes']}B"
        elif event.get("length") is not None:
            extra = f"len {event['length']}"
        rows.append("  ".join([
            paint(f"{event.get('index', 0):02d}", "grey"),
            paint(f"{event['op']:<12}", "cyan"),
            paint(line.ljust(6), "grey"),
            _short(detail, 28).ljust(28),
            paint(extra, "grey"),
        ]).rstrip())
    if len(trace) > limit:
        rows.append(paint(f"… {len(trace) - limit} more boundaries", "grey"))
    return "\n".join(rows)


def _boundary_counts(points: list[dict]) -> str:
    """Count the boundaries only. Internal checks are listed separately, so this
    line always agrees with the crash matrix below it."""
    order = ("pass", "fail", "unsupported", "inconclusive")
    tally = {key: sum(p.get("status") == key for p in points) for key in order}
    if not points:
        return paint("none tested", "yellow")
    parts = [f"{tally[key]} {key}" for key in order if tally[key]]
    return " · ".join(parts) + paint(f"   ({len(points)} tested)", "grey")


def crash_matrix(points: list[dict]) -> str:
    glyph = {"pass": ("·", "green"), "fail": ("✗", "red"),
             "unsupported": ("?", "yellow"), "inconclusive": ("~", "yellow")}
    cells = []
    for point in points[:72]:
        char, colour = glyph.get(point["status"], ("·", "grey"))
        cells.append(paint(char, colour, "bold"))
    return "".join(cells) + (f"  {len(points)} boundaries" if len(points) <= 72 else "")


def verdict_block(run_dir_name: str, report: dict) -> str:
    target = report.get("target") or {}
    scenario = report.get("scenario") or {}
    summary = report.get("summary") or {}
    counts = summary.get("counts") or {}
    timing = report.get("timing") or {}
    checks = report.get("checks") or {}
    rows = [
        "",
        f"{badge(report.get('status'))}  {paint(run_dir_name, 'bold')}",
        kv("target", f"{target.get('name')} ({target.get('kind')}) · "
                     f"sha256 {str(target.get('source_sha256'))[:12]}"),
        kv("scenario", f"{scenario.get('name')} · {len(scenario.get('initial') or {})} committed "
                       f"records → {len(scenario.get('operation', {}).get('payload') or {})}"),
        kv("boundaries", _boundary_counts(report.get("points") or [])),
        kv("matrix", crash_matrix(report.get("points") or [])),
    ]
    functional = checks.get("functional") or {}
    rows.append(kv("uninterrupted", paint("round-trips", "green")
                   if functional.get("status") == "pass" else paint("fails", "red")))
    if timing.get("overhead_ratio"):
        rows.append(kv("instrumentation", f"{timing['overhead_ratio']}× one save "
                                          f"({timing.get('plain_save_s')}s → "
                                          f"{timing.get('traced_save_s')}s)"))
    failures = [p for p in (report.get("points") or []) if p["status"] == "fail"]
    for point in failures[:4]:
        lost = point.get("lost_records") or []
        event = point.get("event") or {}
        rows.append("")
        rows.append(paint(f"  {point['point_id']}", "red", "bold")
                    + paint(f"  crashed after {event.get('op')} on {event.get('path')}"
                            f" (line {point.get('line')})", "grey"))
        rows.append(f"  {paint('reason', 'grey')}  {point.get('reason')}")
        if lost:
            rows.append(f"  {paint('lost', 'grey')}    {', '.join(lost[:8])}"
                        + (" …" if len(lost) > 8 else ""))
        elif point.get("status") == "fail":
            rows.append(f"  {paint('lost', 'grey')}    every previously committed record "
                        "(storage unreadable)")
        recovered = point.get("recovered")
        if recovered is not None:
            rows.append(f"  {paint('after restart', 'grey')} "
                        f"{_short(json.dumps(recovered), 120)}")
        rows.append(f"  {paint('reproduce', 'grey')}   powercut reproduce {run_dir_name} "
                    f"--point {point['point_id']}")
    if report.get("detail"):
        rows.append("")
        rows.append(paint(f"  {report['detail']}", "yellow"))
    rows.append("")
    return "\n".join(rows)


def notice(text: str) -> None:
    print(paint(text, "grey"))
