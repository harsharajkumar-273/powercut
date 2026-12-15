"""Single-writer snapshot store, crash-safe against process kill."""

import json
import os
from pathlib import Path

DATA = Path("orders.json")
TMP = Path("orders.json.tmp")


def load() -> dict[str, str]:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def save(records: dict[str, str]) -> None:
    with TMP.open("w", encoding="utf-8") as stream:
        json.dump(records, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(TMP, DATA)
