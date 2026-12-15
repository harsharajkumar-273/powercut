"""Deterministic crash campaign. Runs only inside the disposable Linux sandbox.

Sequence for one scenario:

1.  Commit the contract's initial state in a fresh process (the seed).
2.  Prove the seed round-trips, so a later failure cannot be blamed on setup.
3.  Run the operation uninterrupted: this is the functional check.
4.  Re-run it under the tracer: discovery of persistence boundaries.
5.  For every boundary, reset the data directory to the seed, replay the same
    operation, SIGKILL it exactly at that boundary, restart the application in
    fresh processes, and judge what was recovered.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from ..verification.contracts import contract_for
from ..verification.oracle import evaluate, summarize
from .tracer import MAX_EVENTS, trace
from .workspace import (WorkspaceError, encode, restore_tree, snapshot_tree,
                        tree_digest)

WORKER = Path(__file__).with_name("worker.py")
PYTHON = sys.executable


def _argv(target: Path, mode: str, payload: str = "-", annotate: str = "-") -> list[str]:
    return [PYTHON, "-B", str(WORKER), str(target), mode, payload, annotate]


def _payload(records: dict) -> str:
    return json.dumps(records, sort_keys=True)


def _point_id(source_sha: str, scenario: str, index: int, prefix: list[dict]) -> str:
    body = json.dumps({"s": source_sha, "c": scenario, "p": prefix}, sort_keys=True)
    return f"fp{index:02d}-{hashlib.sha256(body.encode()).hexdigest()[:10]}"


def _read_load(result: dict) -> tuple[dict | None, str | None]:
    """Parse a restart's observation. Any failure to read means data is gone."""
    if result["status"] == "unsupported":
        raise WorkspaceError(result["detail"])
    if result["status"] != "complete":
        return None, result["detail"] or f"restart {result['status']}"
    try:
        body = json.loads(result["stdout"].strip().splitlines()[-1])
        records = body["records"]
        if not isinstance(records, dict):
            return None, "load() did not return an object"
        return records, None
    except (ValueError, KeyError, IndexError, TypeError):
        tail = result["stdout"].strip()[-400:]
        return None, f"load() failed: {tail or 'no output'}"


def _annotation_lines(path: Path) -> dict[int, int | None]:
    """Map syscall event index -> last Python source line executed before it."""
    lines: dict[int, int | None] = {}
    current: int | None = None
    if not path.exists():
        return lines
    for raw in path.read_text(errors="replace").splitlines():
        if raw.startswith("L "):
            try:
                current = int(raw[2:])
            except ValueError:
                continue
        elif raw.startswith("S "):
            try:
                record = json.loads(raw[2:])
            except ValueError:
                continue
            index = record.get("index")
            if isinstance(index, int):
                lines[index] = current
    return lines


def campaign(job: dict, emit) -> dict:
    started = time.perf_counter()
    root = Path(job["root"])
    source_path = root / "target" / "store.py"
    seed, data, logs = root / "seed", root / "data", root / "logs"
    for directory in (seed, data, logs):
        directory.mkdir(parents=True, exist_ok=True)

    source = source_path.read_text(encoding="utf-8")
    # The module lives *inside* the application directory, like a real app, so a
    # module that writes next to __file__ is still measured rather than silently
    # excluded. It is part of every reset, so every attempt starts byte-identical.
    (seed / "store.py").write_text(source, encoding="utf-8")
    target = seed / "store.py"
    data_target = data / "store.py"
    source_sha = hashlib.sha256(source.encode()).hexdigest()
    contract = contract_for(job["scenario"])
    repeats = max(1, int(job.get("repeats", 2)))
    timeout = float(job.get("timeout", 6))
    only = job.get("only")
    annotate = logs / "annotate.log"

    report: dict = {
        "schema": 1,
        "run_id": job["run_id"],
        "target": {
            "name": job.get("name", contract.name),
            "kind": job.get("kind", "synthetic"),
            "source_sha256": source_sha,
            "source_bytes": len(source.encode()),
            "source_lines": source.count("\n") + 1,
        },
        "fault_model": {
            "name": "process-crash",
            "signal": "SIGKILL",
            "boundary": "successful Linux syscall exit",
            "scope": "target data directory only",
            "power_loss": False,
            "note": "Page cache and device caches survive. This is not a power-failure model.",
        },
        "scenario": {
            "name": contract.name,
            "notes": contract.notes,
            "operation": {"kind": "save", "payload": contract.new},
            "initial": contract.old,
            "allowed_recovery": contract.allowed,
            "protected": contract.protected,
            "deleted": contract.deleted,
            "contract_sha256": contract.digest(),
        },
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "executable": PYTHON,
            "sqlite": sqlite3.sqlite_version,
            "machine": platform.machine(),
            "processor": platform.processor(),
        },
        "checks": {},
        "timing": {},
        "trace": [],
        "points": [],
        "status": "inconclusive",
        "detail": None,
    }

    def reset() -> None:
        restore_tree(data, seed_snapshot)

    def recover() -> tuple[list[dict | None], list[str], dict[str, int]]:
        reads, errors = [], []
        before = snapshot_tree(data)
        for _ in range(2):
            result = trace(_argv(data_target, "load"), data, timeout=timeout)
            record, error = _read_load(result)
            reads.append(record)
            if error:
                errors.append(error)
        after = snapshot_tree(data)
        # Compare only the committed data set: the files that existed in the seed
        # state. A crash artifact created *by* the crash -- SQLite's rollback journal,
        # for one -- may legitimately be consumed during recovery, and counting that as
        # a rewritten store would flag the correct control as inconclusive. Rewriting
        # or deleting a file that held committed records is still caught.
        tracked = set(seed_snapshot)
        before_data = {k: v for k, v in before.items() if k in tracked}
        after_data = {k: v for k, v in after.items() if k in tracked}
        changed = sorted(set(before_data) ^ set(after_data)) or [
            k for k in before_data if before_data[k] != after_data.get(k)]
        readonly = {
            "status": "fail" if changed else "pass",
            "changed": changed,
            "basis": f"{len(tracked)} file(s) present in the seed state",
            "ignored": sorted(set(before) ^ set(after) - set(changed)) or [],
        }
        return reads, errors, readonly

    def save_run(records: dict, stop: list[dict] | None = None,
                 with_annotation: bool = False) -> dict:
        payload = _payload(records)
        if with_annotation:
            annotate.unlink(missing_ok=True)
            return trace(_argv(data_target, "save", payload, "3"), data, stop=stop,
                         timeout=timeout, annotate=annotate)
        return trace(_argv(data_target, "save", payload), data, stop=stop, timeout=timeout)

    try:
        # ---- 1. commit the initial state -------------------------------------
        emit({"event": "phase", "phase": "seed"})
        init = trace(_argv(target, "save", _payload(contract.old)), seed, timeout=timeout)
        if init["status"] != "complete" or init["stdout"].strip() != "ack":
            raise WorkspaceError(init["detail"] or "the initial save did not complete")
        seed_snapshot = snapshot_tree(seed)
        report["checks"]["seed"] = {"status": "pass", "files": sorted(seed_snapshot),
                                    "digest": tree_digest(seed_snapshot)}

        # ---- 2. the seed must round-trip -------------------------------------
        reset()
        reads, errors, readonly = recover()
        seed_state = {"status": "pass" if reads == [contract.old, contract.old] else "fail",
                      "recovered": reads, "errors": errors}
        if seed_state["status"] != "pass":
            report["checks"]["seed"]["detail"] = "the committed seed did not round-trip"
            report["checks"]["seed"].update(seed_state)
            report["detail"] = "the committed seed did not round-trip"
            return report
        report["checks"]["recovery_readonly"] = readonly

        # ---- 3. functional check, no fault injection -------------------------
        emit({"event": "phase", "phase": "functional"})
        reset()
        plain_start = time.perf_counter()
        plain = subprocess.run(_argv(data_target, "save", _payload(contract.new)), cwd=data,
                               env={"PATH": os.defpath, "LC_ALL": "C.UTF-8",
                                    "PYTHONDONTWRITEBYTECODE": "1"},
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=timeout)
        report["timing"]["plain_save_s"] = time.perf_counter() - plain_start
        # No reset here: the point of this check is to read what the
        # uninterrupted operation actually left behind.
        reads, errors, readonly = recover()
        functional = dict(status="pass", ack=plain.stdout.strip().decode(errors="replace"),
                          exit_code=plain.returncode, recovered=reads, errors=errors)
        if plain.returncode or plain.stdout.strip() != b"ack":
            functional["status"] = "fail"
            functional["stderr"] = plain.stderr.decode(errors="replace")[-800:]
        elif reads != [contract.new, contract.new]:
            functional["status"] = "fail"
        report["checks"]["functional"] = functional
        report["checks"]["recovery_readonly_after_save"] = readonly
        if functional["status"] != "pass":
            report["detail"] = "the operation does not work without interruption"
            return report

        # ---- 4. discovery under the tracer -----------------------------------
        emit({"event": "phase", "phase": "discovery"})
        reset()
        trace_start = time.perf_counter()
        discovery = save_run(contract.new, with_annotation=True)
        report["timing"]["traced_save_s"] = time.perf_counter() - trace_start
        # ``raw`` is the exact sequence the replay must reproduce byte for byte,
        # so it must not carry report-only fields. Annotations go to a copy.
        raw = discovery["events"]
        lines = _annotation_lines(annotate)
        report["trace"] = [dict(event, index=index, line=lines.get(index))
                           for index, event in enumerate(raw, 1)]
        events = raw
        if discovery["status"] != "complete" or discovery["stdout"].strip() != "ack":
            raise WorkspaceError(discovery["detail"] or "no acknowledgement under tracing")
        if not events:
            report.update(status="unsupported",
                          detail="the operation issued no traced persistence syscall")
            return report
        if len(events) > MAX_EVENTS:
            raise WorkspaceError("trace event limit exceeded")

        # ---- 4b. coverage self-check -----------------------------------------
        # A boundary can only be tested if the trace found it. Compare what the
        # trace names with what actually changed on disk: a file that changed
        # without a traced operation is a blind spot, not a pass.
        after_discovery = snapshot_tree(data)
        changed = {name for name in set(seed_snapshot) | set(after_discovery)
                   if seed_snapshot.get(name) != after_discovery.get(name)}
        traced = {event.get("path") for event in events if event.get("path")}
        gap = sorted(changed - traced)
        report["checks"]["coverage"] = {
            "status": "pass" if not gap else "inconclusive",
            "changed": sorted(changed), "traced": sorted(traced), "gap": gap,
        }
        if gap:
            emit({"event": "warning", "coverage_gap": gap})

        # ---- 5. acknowledged contract ----------------------------------------
        reads, errors, _ = recover()
        report["checks"]["acknowledged"] = evaluate(contract, reads, errors,
                                                    acknowledged=True)
        emit({"event": "trace", "count": len(events),
              "overhead_ratio": (report["timing"]["traced_save_s"]
                                 / max(report["timing"]["plain_save_s"], 1e-9))})

        # ---- 6. one crash per persistence boundary ---------------------------
        emit({"event": "phase", "phase": "crash"})
        for index, event in enumerate(report["trace"], 1):
            prefix = events[:index]
            point_id = _point_id(source_sha, contract.name, index, prefix)
            if only and point_id != only:
                continue
            emit({"event": "point.start", "index": index, "point_id": point_id,
                  "op": event["op"], "path": event["path"], "line": event["line"]})
            attempts = []
            for _ in range(repeats):
                reset()
                if snapshot_tree(data) != seed_snapshot:
                    raise WorkspaceError("the data directory was not restored")
                attempt_start = time.perf_counter()
                stop = save_run(contract.new, stop=prefix)
                if stop["status"] != "killed":
                    attempt = {"status": "unsupported" if stop["status"] == "unsupported"
                               else "inconclusive",
                               "observed": {"status": stop["status"],
                                            "detail": stop["detail"]},
                               "signal": None}
                else:
                    crashed = snapshot_tree(data)
                    reads, errors, readonly = recover()
                    verdict = evaluate(contract, reads, errors)
                    verdict.update(signal="SIGKILL", readonly=readonly["status"],
                                   files=encode(crashed))
                    attempt = verdict
                attempt["duration_s"] = round(time.perf_counter() - attempt_start, 4)
                attempts.append(attempt)

            statuses = {attempt["status"] for attempt in attempts}
            outcomes = {json.dumps(attempt.get("recovered"), sort_keys=True)
                        for attempt in attempts}
            status = attempts[0]["status"]
            if len(statuses) > 1 or len(outcomes) > 1:
                status = "inconclusive"
            point = {
                "index": index,
                "point_id": point_id,
                "status": status,
                "reproducible": len(statuses) == 1 and len(outcomes) == 1,
                "boundary": {"boundary": "syscall-exit", "signal": "SIGKILL"},
                "event": event,
                "line": event["line"],
                "attempts": attempts,
                "recovered": attempts[0].get("recovered"),
                "expected": contract.allowed,
                "lost_records": attempts[0].get("lost_records", []),
                "reason": attempts[0].get("reason"),
            }
            report["points"].append(point)
            emit({"event": "point.result", "index": index, "point_id": point_id,
                  "status": status, "lost_records": len(point["lost_records"]),
                  "reproducible": point["reproducible"]})

        # ---- 7. verdict ------------------------------------------------------
        extra = [report["checks"]["acknowledged"]["status"],
                 report["checks"]["coverage"]["status"]]
        # A load that mutates storage undermines every verdict in the campaign, both
        # before the operation (seed state) and after it (post-save state).
        for name in ("recovery_readonly", "recovery_readonly_after_save"):
            if (report["checks"].get(name) or {}).get("status") == "fail":
                extra.append("fail")
                break
        # Recovery that rewrites committed storage is reported, not vetoed. A
        # journal-based store (SQLite) rolls its own hot journal back inside load(),
        # and a sidecar-repairing store rebuilds a legal snapshot, so a pass there is
        # correct. What must not happen is silence: the number is stated, and the
        # verdicts at those boundaries describe the post-recovery image.
        mutating = [point["point_id"] for point in report["points"]
                    if any(attempt.get("readonly") == "fail" for attempt in point["attempts"])]
        report["observation"] = {
            "mutating_boundaries": len(mutating),
            "points": len(report["points"]),
            "point_ids": mutating[:12],
            "detail": ("recovery rewrote files that held committed data; those verdicts "
                       "describe the state after recovery ran, not the raw crash image"),
        }
        report["summary"] = summarize(report["points"], extra)
        report["status"] = report["summary"]["status"]
        if only and not report["points"]:
            report["status"] = "inconclusive"
            report["detail"] = "the requested failure point was not reachable"
    except (WorkspaceError, OSError, subprocess.TimeoutExpired, KeyError) as exc:
        report.update(status="unsupported", detail=f"{type(exc).__name__}: {exc}")
    finally:
        report["timing"]["total_s"] = round(time.perf_counter() - started, 3)
        plain_s = report["timing"].get("plain_save_s")
        traced_s = report["timing"].get("traced_save_s")
        if plain_s and traced_s:
            report["timing"]["overhead_ratio"] = round(traced_s / plain_s, 2)
        report["timing"]["plain_save_s"] = round(plain_s, 4) if plain_s else None
        report["timing"]["traced_save_s"] = round(traced_s, 4) if traced_s else None
        emit({"event": "done", "status": report["status"]})
    return report


def finalize(report: dict) -> dict:
    """A report is consumed by the CLI, the API and the dashboard. Keep the shape
    total so no consumer has to special-case a campaign that stopped early."""
    report.setdefault("checks", {})
    report.setdefault("timing", {})
    report.setdefault("trace", [])
    report.setdefault("points", [])
    report.setdefault("target", {})
    report.setdefault("scenario", {})
    report.setdefault("fault_model", {})
    report.setdefault("environment", {})
    report.setdefault("detail", None)
    if "summary" not in report:
        from ..verification.oracle import summarize

        verdicts = [report["checks"].get("acknowledged", {}).get("status", "inconclusive"),
                    report["checks"].get("coverage", {}).get("status", "inconclusive")]
        report["summary"] = summarize(report["points"],
                                      [status for status in verdicts if status])
    report["summary"].setdefault("counts", {})
    return report


def main(argv: list[str]) -> int:
    job_path = Path(argv[1] if len(argv) > 1 else "job.json")
    job = json.loads(job_path.read_text(encoding="utf-8"))

    def emit(payload: dict) -> None:
        sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
        sys.stdout.flush()

    try:
        report = campaign(job, emit)
    except BaseException as exc:  # never lose an artifact to a crash here
        report = {"run_id": job.get("run_id"), "status": "inconclusive", "points": [],
                  "trace": [], "detail": f"engine failure: {type(exc).__name__}: {exc}",
                  "checks": {}, "timing": {}, "target": {}, "scenario": {},
                  "fault_model": {}, "environment": {}}
    Path(job["report_out"]).write_text(json.dumps(finalize(report), indent=1),
                                       encoding="utf-8")
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
