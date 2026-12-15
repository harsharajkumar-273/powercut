"""Exercise upstream TinyDB JSONStorage with one document containing all orders."""

from contextlib import closing
from pathlib import Path

from tinydb.storages import JSONStorage

DATA = Path("orders.json")


def load() -> dict[str, str]:
    if not DATA.exists():
        return {}
    with closing(JSONStorage(str(DATA), encoding="utf-8")) as storage:
        snapshot = storage.read()
        if snapshot is None:
            return {}
        return snapshot["_default"]["1"]


def save(records: dict[str, str]) -> None:
    with closing(JSONStorage(str(DATA), encoding="utf-8")) as storage:
        storage.write({"_default": {"1": records}})
