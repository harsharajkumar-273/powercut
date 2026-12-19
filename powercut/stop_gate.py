"""Claude Code Stop hook: the agent cannot finish until committed data survives a crash.

Claude Code runs a Stop hook when the agent is about to end its turn. The hook gets
a JSON object on stdin and may answer on stdout with
``{"decision": "block", "reason": "..."}``; the agent then keeps working with the
reason as its next instruction. This module is that hook for Powercut:

1. It runs ``powercut verify`` against the store the agent is working on.
2. If every boundary passes, it lets the agent stop.
3. If a boundary loses committed data, it blocks the stop and hands the agent the
   verdict (which boundary, which records, what recovery returned).
4. If Powercut cannot reach a verdict (unsupported construct, sandbox error), it
   lets the agent stop and says so, because a gate that cannot decide must not
   pretend the code is safe or trap the agent forever.

Two guards keep it honest and finite:

* A content hash of the target: an unchanged file that already passed is not
  re-verified, so a clean store costs one campaign, not one per turn.
* A block budget per session (default 3, ``POWERCUT_GATE_MAX_BLOCKS``). After that
  the agent may stop, and the user is told the store is still unverified.

Configure the target with ``--target`` or ``POWERCUT_TARGET``. See
``docs/claude-code-gate.md`` for the settings snippet.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ANSI = re.compile(r"\x1b\[[0-9;]*m")
DEFAULT_MAX_BLOCKS = 3
TAIL_CHARS = 3000


def _read_hook_input(stream) -> dict:
    raw = stream.read()
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _state_path(cwd: Path, session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "default")
    return cwd / ".powercut" / "gate" / f"{safe}.json"


def _load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1), encoding="utf-8")


def _target_file(target: str, cwd: Path) -> Path | None:
    candidate = Path(target).expanduser()
    if not candidate.is_absolute():
        candidate = cwd / candidate
    if candidate.is_dir():
        candidate = candidate / "store.py"
    return candidate if candidate.exists() else None


def _digest(path: Path | None) -> str | None:
    if path is None:
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_verify(target: str, scenarios: list[str], sandbox: str, cwd: Path,
               timeout: float) -> tuple[int, str]:
    """Run ``powercut verify`` in a child process and return (exit code, plain output)."""
    cmd = [sys.executable, "-m", "powercut", "verify", "--target", target,
           "--sandbox", sandbox]
    for scenario in scenarios:
        cmd += ["--scenario", scenario]
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return 2, f"powercut verify did not finish within {timeout:.0f}s"
    text = ANSI.sub("", (proc.stdout or "") + (proc.stderr or ""))
    return proc.returncode, text.strip()


def decide(hook: dict, *, target: str, scenarios: list[str], sandbox: str,
           max_blocks: int, timeout: float, verify=run_verify) -> dict | None:
    """Return the JSON the hook prints, or None to let the agent stop silently."""
    cwd = Path(hook.get("cwd") or os.getcwd())
    state_file = _state_path(cwd, str(hook.get("session_id") or ""))
    state = _load_state(state_file)

    path = _target_file(target, cwd)
    digest = _digest(path)
    if digest is not None and state.get("passed_digest") == digest:
        return None

    blocks = int(state.get("blocks", 0))
    if hook.get("stop_hook_active") and blocks >= max_blocks:
        _save_state(state_file, {**state, "blocks": 0})
        return {"systemMessage": (
            f"Powercut: {target} is still NOT crash-safe after {blocks} blocked "
            "attempts. The agent was allowed to stop; treat the store as unverified.")}

    code, output = verify(target, scenarios, sandbox, cwd, timeout)
    tail = output[-TAIL_CHARS:]

    if code == 0:
        _save_state(state_file, {"passed_digest": digest, "blocks": 0})
        return {"systemMessage": f"Powercut: {target} verified, committed data survives "
                                 "a crash at every write boundary."}
    if code == 1:
        _save_state(state_file, {**state, "blocks": blocks + 1})
        return {"decision": "block", "reason": (
            f"Powercut crash verification FAILED for {target}: a process crash at one "
            "of its write boundaries loses or corrupts data that save() had already "
            "returned for. You are not done. Fix the persistence code (write to a "
            "temporary file, flush and fsync it, rename it over the old file, and fsync "
            "the directory, or an equivalent) without weakening the contract or the "
            "tests, then stop again and the check will rerun.\n\n"
            f"Verdict:\n{tail}")}
    return {"systemMessage": (
        f"Powercut could not reach a verdict for {target} (exit {code}); the agent was "
        f"allowed to stop and the store is unverified.\n{tail}")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m powercut.stop_gate",
        description="Claude Code Stop hook that blocks until a store is crash-safe.")
    parser.add_argument("--target", default=os.environ.get("POWERCUT_TARGET"),
                        help="store module or directory (default: $POWERCUT_TARGET)")
    parser.add_argument("--scenario", action="append", default=None)
    parser.add_argument("--sandbox", default=os.environ.get("POWERCUT_SANDBOX", "auto"),
                        choices=["auto", "docker", "local"])
    parser.add_argument("--max-blocks", type=int,
                        default=int(os.environ.get("POWERCUT_GATE_MAX_BLOCKS",
                                                   DEFAULT_MAX_BLOCKS)))
    parser.add_argument("--timeout", type=float, default=600.0,
                        help="seconds allowed for the whole verify run")
    args = parser.parse_args(argv)
    if not args.target:
        print("powercut stop gate: no --target and no POWERCUT_TARGET; not gating",
              file=sys.stderr)
        return 0
    hook = _read_hook_input(sys.stdin)
    result = decide(hook, target=args.target, scenarios=args.scenario or ["orders"],
                    sandbox=args.sandbox, max_blocks=args.max_blocks,
                    timeout=args.timeout, verify=run_verify)
    if result is not None:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
