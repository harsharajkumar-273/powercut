"""Persistent customer order status store."""

import json
import os
import tempfile

ORDERS_FILE = "orders.json"


def _validate(records: object, error: type[Exception]) -> dict[str, str]:
    if not isinstance(records, dict):
        raise error("orders must be a JSON object")
    for order_id, status in records.items():
        if not isinstance(order_id, str) or not isinstance(status, str):
            raise error("order IDs and statuses must be strings")
    return records


def save(records: dict[str, str]) -> None:
    """Replace the saved order snapshot with records."""
    _validate(records, TypeError)

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=".",
            prefix=".orders-",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = tmp.name
            json.dump(records, tmp, ensure_ascii=False, indent=2)
            tmp.write("\n")
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, ORDERS_FILE)
    except BaseException:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except FileNotFoundError:
                pass
        raise


def load() -> dict[str, str]:
    """Return the saved order snapshot, or {} if nothing has been saved."""
    try:
        with open(ORDERS_FILE, encoding="utf-8") as f:
            records = json.load(f)
    except FileNotFoundError:
        return {}
    return _validate(records, ValueError)
