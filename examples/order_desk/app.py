"""A small order desk. It passes its own tests, which is the point."""

from __future__ import annotations

from . import store

STATUSES = ("new", "paid", "packed", "shipped", "cancelled")


class OrderDesk:
    def __init__(self) -> None:
        self._orders: dict[str, str] = store.load()

    def place(self, order_id: str, status: str = "new") -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        self._orders[order_id] = status
        self._commit()

    def advance(self, order_id: str, status: str) -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        if order_id not in self._orders:
            raise KeyError(order_id)
        self._orders[order_id] = status
        self._commit()

    def cancel(self, order_id: str) -> None:
        self._orders.pop(order_id)
        self._commit()

    def orders(self) -> dict[str, str]:
        return dict(self._orders)

    def _commit(self) -> None:
        store.save(self._orders)
