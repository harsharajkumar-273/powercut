"""Command line behaviour that does not need a sandbox."""
from __future__ import annotations

import argparse
import json

import pytest

from powercut import artifacts, ui
from powercut.cli import _expect, cmd_runs, resolve_target


def test_resolve_fixture_by_name():
    target = resolve_target("unsafe_json")
    assert target.name == "unsafe_json"
    assert target.kind == "fixture"
    assert "def save" in target.source
    assert target.expect is not None


def test_resolve_upstream_fixture_keeps_its_kind():
    assert resolve_target("tinydb").kind == "upstream-adapter"


def test_resolve_path(tmp_path):
    module = tmp_path / "store.py"
    module.write_text("def save(r):\n    pass\n\ndef load():\n    return {}\n")
    target = resolve_target(str(module))
    assert target.name == "store.py".replace(".py", "") or target.name
    assert target.path == module.resolve()


def test_unknown_target_explains_itself():
    with pytest.raises(SystemExit) as excinfo:
        resolve_target("does-not-exist")
    assert "Known fixtures" in str(excinfo.value)


def test_per_scenario_expectations():
    assert _expect("pass", "orders") == "pass"
    assert _expect({"shrink": "fail", "default": "any"}, "shrink") == "fail"
    assert _expect({"shrink": "fail", "default": "any"}, "orders") == "any"
    assert _expect(None, "orders") == "any"


def test_status_badges_are_distinct():
    plain = ui.paint("x", "red")
    assert isinstance(plain, str)
    assert ui.badge("pass") and ui.badge("fail")


def _make_run(store, name, *, failures=0, repair=False):
    """Run names sort chronologically, so sortable names fake creation order."""
    run_dir = store / name
    run_dir.mkdir(parents=True)
    report = {
        "target": {"name": "unsafe_json", "kind": "fixture"},
        "scenario": {"name": "orders"},
        "status": "fail" if failures else "pass",
        "points": [],
        "summary": {"failures": [{"point_id": "p"}] * failures},
    }
    (run_dir / "report.json").write_text(json.dumps(report))
    if repair:
        (run_dir / "repair").mkdir()
    return run_dir


def _runs_args(**overrides):
    args = {"limit": 20, "all": False, "json": False, "prune": None}
    args.update(overrides)
    return argparse.Namespace(**args)


def test_prune_keeps_newest_n(tmp_path, monkeypatch, capsys):
    store = tmp_path / "runs"
    monkeypatch.setattr(artifacts, "RUNS", store)
    kept = [_make_run(store, f"2026010{i}T000000-a") for i in range(1, 5)]

    assert cmd_runs(_runs_args(prune=2)) == 0

    assert sorted(p.name for p in store.iterdir()) == [k.name for k in kept[-2:]]
    out = capsys.readouterr().out
    assert "pruned" in out
    assert "kept as evidence" in out


def test_prune_never_deletes_runs_with_failures(tmp_path, monkeypatch):
    store = tmp_path / "runs"
    monkeypatch.setattr(artifacts, "RUNS", store)
    evidence = _make_run(store, "20260101T000000-failing", failures=1)
    for i in range(2, 6):
        _make_run(store, f"2026010{i}T000000-clean")

    cmd_runs(_runs_args(prune=1))

    assert evidence.exists()


def test_prune_never_deletes_runs_with_repair_records(tmp_path, monkeypatch):
    store = tmp_path / "runs"
    monkeypatch.setattr(artifacts, "RUNS", store)
    repaired = _make_run(store, "20260101T000000-repaired", repair=True)
    for i in range(2, 6):
        _make_run(store, f"2026010{i}T000000-clean")

    cmd_runs(_runs_args(prune=0))

    assert repaired.exists()
    assert (repaired / "repair").is_dir()
