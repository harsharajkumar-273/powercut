"""Development tasks performed by the Nexus-connected agent, with evidence.

The buildathon asks which parts of a project were developed during the event and
with which coding agent. This script makes that answer auditable: it runs the
Nexus-routed harness against this repository on a named task, then records the
prompt, the redacted event stream, the model/token/cost telemetry, the resulting
diff and the verification command's output.

    python scripts/nexus_dev.py --task tasks/prune.md --verify "pytest -q tests/test_cli.py"
    python scripts/nexus_dev.py --task tasks/audit.md --no-edit --verify "true"

A run refuses to start from a dirty tree, so the recorded diff is entirely the
agent's work and can be attributed in the commit message.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from powercut.agents import nexus  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
LOG = REPO / "docs" / "nexus-development"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True).stdout


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", required=True, help="file containing the task prompt")
    parser.add_argument("--verify", default="true", help="command that must pass afterwards")
    parser.add_argument("--budget", type=float, default=1.20)
    parser.add_argument("--timeout", type=float, default=900.0)
    parser.add_argument("--allow-bash", action="store_true",
                        help="let the agent run shell commands (default: file editing only)")
    parser.add_argument("--no-edit", action="store_true",
                        help="analysis only: read files, do not write")
    parser.add_argument("--slug", default=None)
    args = parser.parse_args()

    ok, detail = nexus.available()
    if not ok:
        print(f"nexus unavailable: {detail}")
        return 2
    dirty = git("status", "--porcelain").strip()
    if dirty:
        print("working tree is dirty; commit or stash first so the diff is the agent's:\n"
              + dirty[:800])
        return 2

    task_text = Path(args.task).read_text(encoding="utf-8")
    slug = args.slug or Path(args.task).stem
    started = time.perf_counter()
    out = LOG / slug
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompt.md").write_text(task_text, encoding="utf-8")

    tools = "Read,Glob,Grep" if args.no_edit else (
        "Read,Write,Edit,Glob,Grep,Bash" if args.allow_bash else "Read,Write,Edit,Glob,Grep")
    print(f"{nexus.HARNESS} through Nexus · tools={tools} · budget ${args.budget:.2f}")
    reply = nexus.ask(task_text, mode="tools", workspace=REPO, budget=args.budget,
                      timeout=args.timeout, tools=tools,
                      evidence=out / "agent-events.jsonl")
    telemetry = dict(reply["telemetry"])
    telemetry["tools"] = telemetry.get("tools")

    diff = git("diff", "--stat") + "\n" + git("diff")
    (out / "changes.diff").write_text(diff or "(no file changes)", encoding="utf-8")
    verify = subprocess.run(args.verify, shell=True, cwd=REPO, capture_output=True, text=True)
    (out / "verify.log").write_text(
        f"$ {args.verify}\nexit {verify.returncode}\n\n{verify.stdout}\n{verify.stderr}",
        encoding="utf-8")
    (out / "reply.md").write_text(nexus.redact(reply["text"]), encoding="utf-8")

    # `git diff --stat` is unreliable to parse (patch lines contain "|" too), so
    # take the file list from porcelain output: tracked + untracked, no guessing.
    changed = sorted({
        line[3:].strip().split(" -> ")[-1]
        for line in git("status", "--porcelain").splitlines()
        if len(line) > 3 and not line[3:].strip().endswith("/")
    } - {f"docs/nexus-development/{slug}/{n}"
          for n in ("prompt.md", "changes.diff", "reply.md", "record.json",
                    "verify.log", "agent-events.jsonl")})
    record = {
        "task": Path(args.task).name,
        "slug": slug,
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tools": tools,
        "verify_command": args.verify,
        "verify_exit": verify.returncode,
        "files_changed": changed,
        "telemetry": telemetry,
        "wall_s": round(time.perf_counter() - started, 1),
    }
    (out / "record.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    print(f"  {telemetry.get('model_reported')} · {telemetry.get('wall_s')}s · "
          f"{telemetry.get('input_tokens')} in / {telemetry.get('output_tokens')} out · "
          f"${telemetry.get('cost_usd'):.3f}")
    print(f"  files changed: {record['files_changed'] or 'none'}")
    print(f"  verify: exit {verify.returncode}")
    print(f"  evidence: {out.relative_to(REPO)}")
    return 0 if verify.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
