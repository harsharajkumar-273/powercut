"""The oracle is the product's judge. These tests pin its verdicts."""
from __future__ import annotations

import pytest

from powercut.verification.contracts import SCENARIOS, contract_for
from powercut.verification.oracle import evaluate, summarize

OLD = {"a": "1", "b": "2"}
NEW = {"a": "1", "b": "2", "c": "3"}


@pytest.fixture()
def contract():
    return contract_for("orders")


def test_complete_old_state_is_acceptable_after_interruption(contract):
    verdict = evaluate(contract, [contract.old, contract.old])
    assert verdict["status"] == "pass"
    assert verdict["stable"] is True
    assert verdict["lost_records"] == []


def test_complete_new_state_is_acceptable_after_interruption(contract):
    assert evaluate(contract, [contract.new, contract.new])["status"] == "pass"


def test_partial_write_is_a_failure(contract):
    partial = dict(contract.new)
    partial.pop("ORD-102")
    verdict = evaluate(contract, [partial, partial])
    assert verdict["status"] == "fail"
    assert "ORD-102" in verdict["missing"]


def test_unreadable_storage_loses_every_protected_record(contract):
    verdict = evaluate(contract, [None, None], ["JSONDecodeError: extra data"])
    assert verdict["status"] == "fail"
    assert verdict["storage_unreadable"] is True
    # A total loss must be reported as a total loss, not as "nothing missing".
    assert verdict["lost_records"] == sorted(contract.protected)
    assert verdict["errors"] == ["JSONDecodeError: extra data"]


def test_two_restarts_must_agree(contract):
    verdict = evaluate(contract, [contract.old, contract.new])
    assert verdict["status"] == "fail"
    assert verdict["stable"] is False


def test_acknowledged_operation_must_be_durable(contract):
    assert evaluate(contract, [contract.new, contract.new], acknowledged=True)["status"] == "pass"
    assert evaluate(contract, [contract.old, contract.old], acknowledged=True)["status"] == "fail"


def test_shrink_contract_treats_stale_suffix_as_corruption():
    contract = contract_for("shrink")
    stale = {"ORD-101": "paid", "ORD-102": "awaiting shipment", "ORD-103": "cancelled"}
    verdict = evaluate(contract, [stale, stale])
    assert verdict["status"] == "pass", "the pre-operation state is always acceptable"
    # Acknowledged, that same state is stale: the operation removed ORD-103.
    verdict = evaluate(contract, [stale, stale], acknowledged=True)
    assert verdict["status"] == "fail"
    assert "ORD-103" in verdict["resurrected"]


def test_deleted_records_must_not_reappear(contract):
    contract_old = {"keep": "v", "gone": "w"}
    from powercut.verification.contracts import SnapshotContract

    shrinking = SnapshotContract("t", contract_old, {"keep": "v"})
    assert evaluate(shrinking, [contract_old, contract_old], acknowledged=True)["status"] == "fail"
    assert evaluate(shrinking, [{"keep": "v"}, {"keep": "v"}], acknowledged=True)["status"] == "pass"


def test_values_changed_in_place_are_corruption(contract):
    wrong = dict(contract.old)
    wrong["ORD-101"] = "refunded"
    verdict = evaluate(contract, [wrong, wrong])
    assert verdict["status"] == "fail"
    assert "ORD-101" in verdict["corrupted"]


def test_protected_set_excludes_keys_the_operation_rewrites(contract):
    assert set(contract.protected) == {"ORD-101", "ORD-102"}
    assert set(contract_for("shrink").deleted) == {"ORD-103"}


def test_every_scenario_has_a_contract_digest():
    for name, contract in SCENARIOS.items():
        assert len(contract.digest()) == 64, name
        assert contract.old != contract.new, name


def test_summary_ranks_failure_above_everything():
    points = [{"point_id": "a", "status": "pass"}, {"point_id": "b", "status": "fail"}]
    assert summarize(points)["status"] == "fail"
    assert summarize([{"point_id": "a", "status": "inconclusive"}])["status"] == "inconclusive"
    assert summarize([{"point_id": "a", "status": "pass"}])["status"] == "pass"
    # No tested boundary is not a pass.
    assert summarize([])["status"] == "inconclusive"


def test_summary_counts_boundaries_only():
    points = [{"point_id": "a", "status": "pass"}, {"point_id": "b", "status": "pass"}]
    summary = summarize(points, ["pass", "fail"])
    # the coverage check failed, so the campaign is not a pass ...
    assert summary["status"] == "fail"
    # ... but the boundary counts still describe the matrix exactly.
    assert summary["counts"] == {"pass": 2, "fail": 0, "unsupported": 0, "inconclusive": 0}
    assert summary["checks"] == {"pass": 1, "fail": 1, "unsupported": 0, "inconclusive": 0}
