"""End-to-end engine test. Needs Linux or Docker; skipped otherwise.

These are the tests that matter most: they assert the verifier's actual verdicts
on a deliberately unsafe writer and on two correctly implemented controls.
"""
from __future__ import annotations

import platform
import shutil
from pathlib import Path

import pytest

from powercut import verify
from powercut.sandbox import Sandbox, SandboxError

REPO = Path(__file__).resolve().parent.parent


def _sandbox() -> Sandbox:
    try:
        return Sandbox("auto")
    except SandboxError as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"no sandbox available: {exc}")


def _fixture(name: str):
    return (REPO / "fixtures" / name / "store.py").read_text(encoding="utf-8")


def test_unsafe_writer_loses_committed_data(tmp_path: Path):
    sandbox = _sandbox()
    campaign = verify.run_campaign(_fixture("unsafe_json"), name="unsafe_json",
                                   kind="fixture", scenario="orders", repeats=2,
                                   timeout=8.0, budget=300.0, sandbox=sandbox)
    assert campaign.status == "fail", campaign.report.get("detail")
    failures = campaign.failures
    assert failures, "the unsafe writer must expose at least one failing boundary"
    assert any(point["lost_records"] for point in failures)
    # The write itself may be atomic with respect to a process kill; truncation
    # before the write is what destroys the previous snapshot.
    assert any(point["event"]["op"] == "open_trunc" for point in failures)
    for point in failures:
        assert point["reproducible"] is True
        assert point["line"], "a failing boundary must be attributed to a source line"


@pytest.mark.parametrize("name", ["atomic_json", "sqlite_store"])
def test_controls_satisfy_the_contract(name: str):
    sandbox = _sandbox()
    campaign = verify.run_campaign(_fixture(name), name=name, kind="fixture",
                                   scenario="orders", repeats=2, timeout=8.0,
                                   budget=300.0, sandbox=sandbox)
    assert campaign.status == "pass", campaign.report.get("detail")
    assert campaign.report["checks"]["functional"]["status"] == "pass"
    assert campaign.report["checks"]["acknowledged"]["status"] == "pass"
    assert campaign.report["checks"]["coverage"]["status"] == "pass"
    assert len(campaign.report["points"]) >= 3


def test_recovery_that_rewrites_storage_is_reported_not_hidden():
    """A store that repairs itself on load passes, and the report says so plainly.

    Its sidecar rebuild is a genuine recovery: the state it lands in is a legal one,
    so vetoing the pass would be a false alarm -- SQLite does the same thing when it
    rolls a hot journal back inside `load()`. What the report must never do is stay
    silent about it, because those verdicts describe the post-repair image rather
    than the raw crash image.
    """
    sandbox = _sandbox()
    campaign = verify.run_campaign(_fixture("self_repairing"), name="self_repairing",
                                   kind="fixture", scenario="orders", repeats=2,
                                   timeout=8.0, budget=300.0, sandbox=sandbox)
    assert campaign.status == "pass", campaign.report.get("detail")
    mutating = [point for point in campaign.report["points"]
                if any(attempt.get("readonly") == "fail" for attempt in point["attempts"])]
    assert mutating, "the fixture must rewrite storage during recovery"
    observation = campaign.report["observation"]
    assert observation["mutating_boundaries"] == len(mutating)
    assert set(observation["point_ids"]) <= {point["point_id"] for point in mutating}
    assert "after recovery ran" in observation["detail"]


def test_second_run_is_identical(tmp_path: Path):
    sandbox = _sandbox()
    first = verify.run_campaign(_fixture("unsafe_json"), name="unsafe_json", kind="fixture",
                                scenario="orders", repeats=2, timeout=8.0,
                                budget=300.0, sandbox=sandbox)
    second = verify.run_campaign(_fixture("unsafe_json"), name="unsafe_json", kind="fixture",
                                 scenario="orders", repeats=2, timeout=8.0,
                                 budget=300.0, sandbox=sandbox)
    a = [(p["point_id"], p["status"]) for p in first.report["points"]]
    b = [(p["point_id"], p["status"]) for p in second.report["points"]]
    assert a == b, "failure-point identifiers and verdicts must be stable"


def test_single_point_replay(tmp_path: Path):
    sandbox = _sandbox()
    campaign = verify.run_campaign(_fixture("unsafe_json"), name="unsafe_json",
                                   kind="fixture", scenario="orders", repeats=2,
                                   timeout=8.0, budget=300.0, sandbox=sandbox)
    target = campaign.failures[0]["point_id"]
    replay = verify.run_campaign(_fixture("unsafe_json"), name="unsafe_json",
                                 kind="fixture", scenario="orders", repeats=2,
                                 timeout=8.0, budget=300.0, sandbox=sandbox, point=target)
    assert [p["point_id"] for p in replay.report["points"]] == [target]
    assert replay.report["points"][0]["status"] == "fail"


def test_upstream_tinydb_shrink_is_unsafe():
    """TinyDB 4.8.2 rewrites its JSON file in place; a shorter snapshot leaves a
    stale tail, so the store does not survive the interruption."""
    if not (REPO / "fixtures" / "tinydb" / "store.py").exists():
        pytest.skip("tinydb fixture missing")
    sandbox = _sandbox()
    campaign = verify.run_campaign(_fixture("tinydb"), name="tinydb",
                                   kind="upstream-adapter", scenario="shrink",
                                   repeats=2, timeout=8.0, budget=300.0, sandbox=sandbox)
    assert campaign.status == "fail", "expected the documented upstream defect"
    assert campaign.failures[0]["reason"]


def test_example_app_passes_its_own_tests_and_fails_powercut():
    """The demo's opening claim, enforced: the app's suite is green and its
    persistence layer still loses committed data when a save is interrupted."""
    import subprocess
    import sys

    example = REPO / "examples" / "order_desk"
    if not example.exists():
        pytest.skip("example app missing")
    suite = subprocess.run([sys.executable, "-m", "pytest", str(example), "-q"],
                           capture_output=True, text=True, cwd=str(REPO),
                           env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8",
                                "PYTHONPATH": str(REPO)})
    assert suite.returncode == 0, suite.stdout[-800:]

    sandbox = _sandbox()
    campaign = verify.run_campaign((example / "store.py").read_text(encoding="utf-8"),
                                   name="order_desk", kind="project", scenario="orders",
                                   repeats=2, timeout=8.0, budget=300.0, sandbox=sandbox)
    assert campaign.status == "fail", campaign.report.get("detail")
    assert campaign.functional, "the store must work when nothing interrupts it"
    assert campaign.failures[0]["lost_records"] == ["ORD-101", "ORD-102"]
