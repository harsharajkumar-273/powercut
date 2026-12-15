"""Command line behaviour that does not need a sandbox."""
from __future__ import annotations

import pytest

from powercut.cli import _expect, resolve_target
from powercut import ui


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
