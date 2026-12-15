"""Evaluation of a recovered state against a contract.

The oracle is intentionally small and boring: it compares the state observed by
two independent restarts against the allowed states, and it names the committed
records that are gone. It never inspects the target's source code, so it cannot
be talked out of a verdict by a patch.
"""
from __future__ import annotations

from typing import Any

from .contracts import SnapshotContract

PASS = "pass"
FAIL = "fail"


def _recovered_view(reads: list[dict[str, str] | None]) -> list[Any]:
    return [None if read is None else read for read in reads]


def evaluate(
    contract: SnapshotContract,
    reads: list[dict[str, str] | None],
    errors: list[str] | None = None,
    acknowledged: bool = False,
) -> dict[str, Any]:
    """Judge a recovered snapshot.

    ``reads`` are the states observed by successive fresh restarts of the target
    application after the interruption (``None`` when the application failed to
    start or could not read its own storage).

    ``acknowledged`` is True only when the interrupted run had already returned
    successfully from its persistence call. Then the operation is committed and
    only ``new`` is acceptable.
    """
    errors = errors or []
    allowed = [contract.new] if acknowledged else contract.allowed
    unreadable = [i for i, read in enumerate(reads) if read is None]
    stable = len(reads) == 2 and reads[0] is not None and reads[0] == reads[1]

    if unreadable:
        verdict = FAIL
    elif not stable:
        verdict = FAIL
    elif any(read not in allowed for read in reads):
        verdict = FAIL
    else:
        verdict = PASS

    # Always describe the damage against both the pre-operation state and the
    # expected post-operation state, so a report never depends on the verdict.
    observable = [read for read in reads if read is not None]
    protected = contract.protected
    expected_new = contract.new

    if unreadable:
        # Nothing could be read back: every protected record is inaccessible.
        missing = dict(protected)
    else:
        missing = {k: v for k, v in protected.items()
                   if any(k not in read for read in observable)}
    corrupted = {k: v for k, v in protected.items()
                 if any(k in read and read[k] != v for read in observable)}
    # Records the acknowledged operation deletes must not reappear afterwards.
    resurrected = {k: v for k, v in contract.deleted.items()
                   if acknowledged and any(read.get(k) == v for read in observable)}
    unexpected_new = {k: v for k, v in expected_new.items()
                      if observable and any(k in read and read[k] != v for read in observable)}

    reason = None
    if unreadable:
        reason = "restarted application could not read its own storage"
    elif not stable:
        reason = "two independent restarts observed different states" if unreadable == [] and len(reads) == 2 and reads[0] is not None and reads[1] is not None else "restart did not produce two comparable states"
    elif any(read not in allowed for read in reads):
        reason = "recovered state is neither the committed pre-operation state nor the complete new state"

    return {
        "status": verdict,
        "reason": reason,
        "acknowledged": acknowledged,
        "stable": stable,
        "recovered": reads,
        "allowed": allowed,
        "missing": missing,
        "corrupted": corrupted,
        "resurrected": resurrected,
        "unexpected": unexpected_new,
        "unreadable": bool(unreadable),
        "storage_unreadable": bool(unreadable),
        "errors": errors,
        "lost_records": sorted(set(missing) | set(corrupted)),
    }


def summarize(points: list[dict[str, Any]], checks: list[str] = ()) -> dict[str, Any]:
    """Aggregate a campaign.

    ``counts`` covers tested boundaries only, so it always matches the crash
    matrix a user is looking at. ``checks`` reports the internal verdicts
    (acknowledged durability, trace coverage) separately. The overall ``status``
    considers both: a campaign cannot be a pass because its boundaries passed
    while its coverage check failed.
    """
    boundary_statuses = [point["status"] for point in points]
    statuses = boundary_statuses + list(checks)
    counts = {key: boundary_statuses.count(key)
              for key in ("pass", "fail", "unsupported", "inconclusive")}
    check_counts = {key: list(checks).count(key)
                    for key in ("pass", "fail", "unsupported", "inconclusive")}
    failing = [key for key in ("fail", "unsupported", "inconclusive") if key in statuses]
    if failing:
        status = failing[0]
    else:
        # Every boundary and every check passed, and something was actually tested.
        status = PASS if points else "inconclusive"
    return {
        "status": status,
        "counts": counts,
        "checks": check_counts,
        "tested": len(points),
        "failures": [p["point_id"] for p in points if p["status"] == FAIL],
    }
