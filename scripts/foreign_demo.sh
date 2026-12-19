#!/usr/bin/env bash
# The Stop hook on a fresh folder outside the Powercut repository.
#
# The folder holds a small order app that has nothing to do with Powercut: an
# ordinary JSON store of the kind an agent writes. Claude Code runs the Stop hook
# when the agent tries to finish; the hook runs `powercut verify` on that store,
# blocks with the verdict while committed data can be lost, and releases once the
# store is fixed. The Stop event is fed on stdin exactly as Claude Code sends it.
#
# Usage: scripts/foreign_demo.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
PY="${POWERCUT_PYTHON:-$REPO/.venv/bin/python}"
[ -x "$PY" ] || PY="$(command -v python3)"
SANDBOX="${POWERCUT_SANDBOX:-docker}"
DEMO="$(mktemp -d "${TMPDIR:-/tmp}/powercut-foreign-XXXXXX")"
trap 'rm -rf "$DEMO"' EXIT

cd "$DEMO"
echo "fresh folder: $DEMO"
echo

# --- someone else's app: an ordinary JSON order store, written in place ------
cat > orders.py <<'PY'
"""Order store for a small app: one JSON snapshot, rewritten on every save."""
import json
from pathlib import Path

DATA = Path("orders.json")


def load() -> dict[str, str]:
    if not DATA.exists():
        return {}
    return json.loads(DATA.read_text(encoding="utf-8"))


def save(records: dict[str, str]) -> None:
    with DATA.open("w", encoding="utf-8") as stream:
        json.dump(records, stream, sort_keys=True)
PY

# --- the whole hook setup: one settings file ---------------------------------
mkdir -p .claude
cat > .claude/settings.json <<JSON
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "POWERCUT_TARGET=orders.py $PY -m powercut.stop_gate --sandbox $SANDBOX",
            "timeout": 600
          }
        ]
      }
    ]
  }
}
JSON
echo "added .claude/settings.json (Stop hook → powercut.stop_gate)"
echo

stop() {
  printf '{"cwd":"%s","session_id":"foreign-demo","stop_hook_active":false}' "$DEMO" \
    | POWERCUT_TARGET=orders.py PYTHONPATH="$REPO" "$PY" -m powercut.stop_gate --sandbox "$SANDBOX"
}

echo "== the agent tries to finish =="
stop
echo

# --- the agent fixes the store: temp file, fsync, rename, fsync directory ----
cat > orders.py <<'PY'
"""Order store for a small app: one JSON snapshot replaced atomically."""
import json
import os
from pathlib import Path

DATA = Path("orders.json")
STAGING = Path("orders.json.tmp")


def load() -> dict[str, str]:
    if not DATA.exists():
        return {}
    return json.loads(DATA.read_text(encoding="utf-8"))


def save(records: dict[str, str]) -> None:
    with STAGING.open("w", encoding="utf-8") as stream:
        json.dump(records, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(STAGING, DATA)
    directory = os.open(".", os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
PY

echo "== the agent fixes the store and tries to finish again =="
stop
echo

echo "== a third stop: unchanged and already verified, served from the hash cache =="
stop
echo "(no output above = released)"
