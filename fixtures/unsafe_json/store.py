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
