"""Same shelve API, default backend (gdbm on this image): a backend control."""

import shelve

STATE = "state"


def load() -> dict[str, str]:
    with shelve.open(STATE) as db:
        return dict(db.get("records", {}))


def save(records: dict[str, str]) -> None:
    with shelve.open(STATE) as db:
        db["records"] = dict(records)
        db.sync()
