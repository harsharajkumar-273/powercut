"""Independent correctness contracts for whole-snapshot persistence.

A contract is *not* "the file parses". It states which states a restarted
application is allowed to observe, and which previously committed information
must never disappear. Contracts are authored and reviewed outside the target
workspace and are never writable by a repair agent.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SnapshotContract:
    """Whole-snapshot replacement: save(new) replaces everything saved before.

    Recovery after an unacknowledged interruption may observe exactly ``old``
    (the operation never became visible) or ``new`` (it became visible in full).
    Nothing else, and never a partially written mixture, is acceptable.
    """

    name: str
    old: dict[str, str]
    new: dict[str, str]
    notes: str = ""
    # Keys present in old and absent from new are legitimately deleted by the
    # acknowledged operation. They are not "protected" for that reason.
    protected_keys: tuple[str, ...] = field(default_factory=tuple)

    def digest(self) -> str:
        body = json.dumps({"old": self.old, "new": self.new}, sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()

    @property
    def allowed(self) -> list[dict[str, str]]:
        return [self.old, self.new]

    @property
    def protected(self) -> dict[str, str]:
        """Records that exist before the operation and must survive it verbatim."""
        if self.protected_keys:
            keys = [k for k in self.protected_keys if k in self.old]
        else:
            keys = [k for k in self.old if self.new.get(k) == self.old[k]]
        return {k: self.old[k] for k in keys}

    @property
    def deleted(self) -> dict[str, str]:
        """Records the acknowledged operation removes. They must stay removed."""
        return {k: v for k, v in self.old.items() if k not in self.new}


def _ledger() -> tuple[dict[str, str], dict[str, str]]:
    """~190 ledger entries. Large enough that CPython splits the write into
    several write(2) calls, which is what exposes partial-write tearing."""
    old = {f"TX-{i:04d}": f"debit {i*7 % 991}.{i%97:02d} USD settled by terminal "
                         f"{i % 13} on trading day {i % 251:03d}" for i in range(420)}
    new = dict(old)
    for i in range(0, 420, 3):
        new[f"TX-{i:04d}"] = f"credit {i*3 % 811}.{i%89:02d} USD settled by terminal " \
                            f"{i % 13} on trading day {i % 251:03d}"
    return old, new


_LEDGER_OLD, _LEDGER_NEW = _ledger()

SCENARIOS: dict[str, SnapshotContract] = {
    "orders": SnapshotContract(
        name="orders",
        old={"ORD-101": "paid", "ORD-102": "packed"},
        new={"ORD-101": "paid", "ORD-102": "packed", "ORD-103": "new"},
        notes="Growth: the operation appends one committed record.",
    ),
    "shrink": SnapshotContract(
        name="shrink",
        old={"ORD-101": "paid", "ORD-102": "awaiting shipment", "ORD-103": "cancelled"},
        new={"ORD-101": "paid", "ORD-102": "sent"},
        notes="Shrink: stale suffix from the old snapshot must not survive.",
    ),
    "unicode": SnapshotContract(
        name="unicode",
        old={"注文-1": "支払い済み", "café": "expédié", "Ω": "x" * 237},
        new={"注文-1": "支払い済み", "café": "livré", "z": "7"},
        notes="Multibyte keys and values; byte-length differs from character length.",
    ),
    "ledger": SnapshotContract(
        name="ledger",
        old=_LEDGER_OLD,
        new=_LEDGER_NEW,
        notes="Large snapshot: the replacement spans several write(2) calls.",
    ),
    "heldout": SnapshotContract(
        name="heldout",
        old={"a": "Ω", "b": "x" * 237, "c": "0", "d": "kept"},
        new={"a": "Ω", "b": "y", "z": "7", "d": "kept"},
        notes="Held-out case. Never shown to a repair agent; used only for final scoring.",
    ),
}

# The held-out case is the independent final verifier for the benchmark and the
# repair loop. Public cases are usable at any time by a developer.
PUBLIC_SCENARIOS = tuple(name for name in SCENARIOS if name != "heldout")
HELD_OUT = "heldout"


def contract_for(name: str) -> SnapshotContract:
    try:
        return SCENARIOS[name]
    except KeyError:  # pragma: no cover - guarded by the CLI
        raise KeyError(f"unknown scenario {name!r}; known: {sorted(SCENARIOS)}") from None
