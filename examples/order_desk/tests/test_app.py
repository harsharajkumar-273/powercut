"""Ordinary functional tests. They all pass, and none of them crashes anything."""

import os

import pytest

from examples.order_desk.app import OrderDesk


@pytest.fixture(autouse=True)
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    yield tmp_path


def test_places_orders_and_lists_them():
    desk = OrderDesk()
    desk.place("ORD-101")
    desk.place("ORD-102", "paid")
    assert desk.orders() == {"ORD-101": "new", "ORD-102": "paid"}


def test_state_survives_a_restart():
    OrderDesk().place("ORD-101", "paid")
    assert OrderDesk().orders() == {"ORD-101": "paid"}


def test_advances_and_cancels():
    desk = OrderDesk()
    desk.place("ORD-101")
    desk.advance("ORD-101", "packed")
    desk.place("ORD-102")
    desk.cancel("ORD-102")
    assert OrderDesk().orders() == {"ORD-101": "packed"}


def test_unicode_round_trips():
    desk = OrderDesk()
    desk.place("注文-1", "paid")
    assert OrderDesk().orders() == {"注文-1": "paid"}


def test_rejects_unknown_status():
    with pytest.raises(ValueError):
        OrderDesk().place("ORD-101", "teleported")


def test_no_file_before_first_order():
    assert not os.path.exists("orders.json")
    assert OrderDesk().orders() == {}
