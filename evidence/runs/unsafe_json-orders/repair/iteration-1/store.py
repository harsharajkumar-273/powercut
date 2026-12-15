"""Crash-safe snapshot store: write-then-rename keeps the committed snapshot readable at every syscall boundary."""

import json
import os
import tempfile
from pathlib import Path

DATA = Path("orders.json")


def load() -> dict[str, str]:
    if not DATA.exists():
        return {}
    return json.loads(DATA.read_text(encoding="utf-8"))


def save(records: dict[str, str]) -> None:
    fd, tmp = tempfile.mkstemp(dir=DATA.parent, prefix=DATA.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(records, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, DATA)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
