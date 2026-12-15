You are repairing a Python module that Powercut has already proven unsafe.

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

## Scenario
Growth: the operation appends one committed record.

## Verified failures: 1 boundary/boundaries lost committed data

### fp01-e9079d328f
- interrupted with SIGKILL immediately after `open_trunc` on `orders.json` (source line 16)
- expected after restart: the previous snapshot, or the complete new one
- observed after restart: [null, null]
- reason: restarted application could not read its own storage
- reproducible in 2 independent attempts
- previously committed records no longer recoverable: ORD-101, ORD-102
## Bytes on disk at the moment of the crash
--- orders.json (0 bytes) ---

--- store.py (422 bytes) ---
"""Deliberately unsafe control for the single-writer snapshot contract."""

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


## Persistence boundaries discovered (uninterrupted run)
01 open_trunc   L16    orders.json
02 write        L17    orders.json, 58 bytes
03 close        L17    orders.json

## Current source
```python
"""Deliberately unsafe control for the single-writer snapshot contract."""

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
```

Return the complete corrected module in a single ```python block, with no prose outside the block.
