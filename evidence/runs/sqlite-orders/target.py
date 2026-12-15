"""One snapshot per explicit transaction with a rollback journal and FULL sync."""

import sqlite3
from contextlib import closing
from pathlib import Path

DATA = Path("orders.sqlite3")


def load() -> dict[str, str]:
    if not DATA.exists():
        return {}
    with closing(sqlite3.connect(DATA)) as db:
        return dict(db.execute("SELECT id, value FROM orders"))


def save(records: dict[str, str]) -> None:
    with closing(sqlite3.connect(DATA, isolation_level=None)) as db:
        mode = db.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
        if mode != "delete":
            raise RuntimeError(f"Expected DELETE journal, got {mode}")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("DELETE FROM orders")
        db.executemany("INSERT INTO orders VALUES (?, ?)", records.items())
        db.execute("COMMIT")
