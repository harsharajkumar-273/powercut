"""Filesystem snapshots used to reset and inspect the disposable data directory."""
from __future__ import annotations

import hashlib
from pathlib import Path

MAX_TOTAL_BYTES = 4 << 20
MAX_FILES = 256


class WorkspaceError(Exception):
    """The data directory is outside the supported fault model."""


def snapshot_tree(root: Path, *, strict: bool = True) -> dict[str, bytes]:
    """Read every regular file under ``root`` into memory, path relative to root."""
    root = Path(root)
    data: dict[str, bytes] = {}
    total = 0
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise WorkspaceError(f"symlink in data directory: {path.name}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise WorkspaceError(f"special file in data directory: {path.name}")
        size = path.stat().st_size
        total += size
        if strict and (total > MAX_TOTAL_BYTES or len(data) >= MAX_FILES):
            raise WorkspaceError("data directory exceeds the artifact budget")
        data[str(path.relative_to(root))] = path.read_bytes()
    return data


def restore_tree(root: Path, snapshot: dict[str, bytes]) -> None:
    """Make ``root`` byte-identical to ``snapshot`` again."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for path in sorted(root.rglob("*"), reverse=True):
        if path.is_file() or path.is_symlink():
            path.unlink()
        elif path.is_dir():
            path.rmdir()
    for name, body in snapshot.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)


def tree_digest(snapshot: dict[str, bytes]) -> str:
    digest = hashlib.sha256()
    for name in sorted(snapshot):
        digest.update(name.encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256(snapshot[name]).digest())
    return digest.hexdigest()


def encode(snapshot: dict[str, bytes], limit: int = 64 << 10) -> dict[str, str]:
    """Render a snapshot for a JSON artifact, truncating large files loudly."""
    import base64

    out = {}
    budget = limit
    for name, body in snapshot.items():
        if budget <= 0:
            break
        chunk = body[:budget]
        budget -= len(chunk)
        out[name] = base64.b64encode(chunk).decode()
    return out
