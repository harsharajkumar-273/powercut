"""Single writer in a private directory. A leftover staging file is disposable."""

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
