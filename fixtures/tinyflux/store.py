"""Exercise upstream TinyFlux 1.3.1 CSVStorage through its public database API.

One point per order in the ``orders`` measurement: the order id is a tag, the
status is a field. ``save()`` applies the smallest diff it can: inserts append,
changed records go through ``update()`` and removed records through ``remove()``,
which are the paths that rewrite the CSV through a temporary file and
``shutil.copy`` it over the live file.
"""

from datetime import datetime, timezone
from pathlib import Path

from tinyflux import MeasurementQuery, Point, TagQuery, TinyFlux

DATA = Path("orders.csv")
MEASUREMENT = "orders"
STAMP = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _query():
    return MeasurementQuery() == MEASUREMENT


def _point(order: str, status: str) -> Point:
    return Point(measurement=MEASUREMENT, time=STAMP, tags={"order": order}, fields={"status": status})


def load() -> dict[str, str]:
    if not DATA.exists():
        return {}
    db = TinyFlux(str(DATA))
    try:
        return {point.tags["order"]: str(point.fields["status"]) for point in db.search(_query())}
    finally:
        db.close()


def save(records: dict[str, str]) -> None:
    db = TinyFlux(str(DATA))
    try:
        query = _query()
        existing = {point.tags["order"]: str(point.fields["status"]) for point in db.search(query)}
        for order, status in records.items():
            if order not in existing:
                db.insert(_point(order, status))
            elif existing[order] != status:
                db.update((TagQuery().order == order) & query, fields={"status": status})
        for order in existing:
            if order not in records:
                db.remove((TagQuery().order == order) & query)
    finally:
        db.close()
