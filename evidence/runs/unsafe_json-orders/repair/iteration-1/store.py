"""Crash-safe single-writer snapshot store."""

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
    payload = json.dumps(records, sort_keys=True)
    directory = DATA.parent
    fd, tmp_name = tempfile.mkstemp(dir=directory, prefix=".orders-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, DATA)
        dir_fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise
