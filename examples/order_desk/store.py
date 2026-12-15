"""Persistence for the order desk: one JSON snapshot in the working directory."""

import json
from pathlib import Path

DATA = Path("orders.json")


def load() -> dict[str, str]:
    if not DATA.exists():
        return {}
    return json.loads(DATA.read_text(encoding="utf-8"))


def save(records: dict[str, str]) -> None:
    with DATA.open("w", encoding="utf-8") as stream:
        json.dump(records, stream, ensure_ascii=False, sort_keys=True)
