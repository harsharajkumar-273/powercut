"""Python's own shelve over dbm.dumb: two files, no atomic commit across them."""

import dbm.dumb
import shelve

STATE = "state"


def _shelf() -> shelve.Shelf:
    return shelve.Shelf(dbm.dumb.open(STATE, "c"), writeback=False)


def load() -> dict[str, str]:
    with _shelf() as db:
        return dict(db.get("records", {}))


def save(records: dict[str, str]) -> None:
    with _shelf() as db:
        db["records"] = dict(records)
        db.sync()
