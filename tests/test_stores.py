"""Ordinary uninterrupted snapshot tests shared across all four stores."""

import unittest
from contextlib import chdir
from importlib import import_module
from tempfile import TemporaryDirectory


class StoreTests(unittest.TestCase):
    def test_round_trip_and_replace(self):
        for target in ("unsafe_json", "atomic_json", "sqlite_store", "tinydb"):
            with self.subTest(target=target), TemporaryDirectory() as work, chdir(work):
                store = import_module(f"fixtures.{target}.store")
                self.assertEqual(store.load(), {})
                for snapshot in (
                    {"A": "paid", "B": "processing"},
                    {"A": "paid", "B": "processing", "C": "café"},
                    {"A": "paid", "B": "sent"},
                    {},
                ):
                    store.save(snapshot)
                    self.assertEqual(store.load(), snapshot)
                    self.assertEqual(store.load(), snapshot)
