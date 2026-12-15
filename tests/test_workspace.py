"""Filesystem snapshot helpers used to reset and inspect the workdir."""
from __future__ import annotations

from pathlib import Path

import pytest

from powercut.engine.workspace import (WorkspaceError, encode, restore_tree,
                                       snapshot_tree, tree_digest)


def test_round_trip(tmp_path: Path):
    (tmp_path / "a.json").write_bytes(b'{"a": 1}')
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "b.bin").write_bytes(b"\x00\x01")
    snap = snapshot_tree(tmp_path)
    assert set(snap) == {"a.json", "nested/b.bin"}
    (tmp_path / "a.json").write_bytes(b"torn")
    (tmp_path / "junk").write_text("x")
    restore_tree(tmp_path, snap)
    assert snapshot_tree(tmp_path) == snap
    assert not (tmp_path / "junk").exists()


def test_digest_is_order_independent(tmp_path: Path):
    snap = {"b": b"2", "a": b"1"}
    assert tree_digest(snap) == tree_digest({"a": b"1", "b": b"2"})
    assert tree_digest(snap) != tree_digest({"a": b"1", "b": b"3"})


def test_symlinks_are_outside_the_fault_model(tmp_path: Path):
    (tmp_path / "real").write_text("x")
    (tmp_path / "link").symlink_to(tmp_path / "real")
    with pytest.raises(WorkspaceError):
        snapshot_tree(tmp_path)


def test_encode_truncates_without_failing(tmp_path: Path):
    snap = {"big": b"x" * 100}
    encoded = encode(snap, limit=10)
    assert set(encoded) == {"big"}
    import base64

    assert len(base64.b64decode(encoded["big"])) == 10
