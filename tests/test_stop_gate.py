"""The Claude Code Stop hook: block on a failing verdict, release on pass or no verdict."""
from __future__ import annotations

import io
import json
import sys

from powercut import stop_gate


def _store(tmp_path, body="def save(r):\n    pass\n\ndef load():\n    return {}\n"):
    path = tmp_path / "store.py"
    path.write_text(body)
    return path


def _fake(code, text="verdict"):
    calls = []

    def verify(target, scenarios, sandbox, cwd, timeout):
        calls.append(target)
        return code, text
    return verify, calls


def _decide(tmp_path, verify, *, active=False, max_blocks=3):
    hook = {"cwd": str(tmp_path), "session_id": "s1", "stop_hook_active": active}
    return stop_gate.decide(hook, target="store.py", scenarios=["orders"],
                            sandbox="local", max_blocks=max_blocks, timeout=5,
                            verify=verify)


def test_failing_verdict_blocks_the_stop(tmp_path):
    _store(tmp_path)
    verify, _ = _fake(1, "boundary 3 lost order-7")
    result = _decide(tmp_path, verify)
    assert result["decision"] == "block"
    assert "order-7" in result["reason"]


def test_passing_verdict_releases_and_is_cached(tmp_path):
    _store(tmp_path)
    verify, calls = _fake(0)
    assert "decision" not in _decide(tmp_path, verify)
    assert _decide(tmp_path, verify) is None
    assert len(calls) == 1


def test_editing_the_store_invalidates_the_cache(tmp_path):
    path = _store(tmp_path)
    verify, calls = _fake(0)
    _decide(tmp_path, verify)
    path.write_text(path.read_text() + "\n# changed\n")
    _decide(tmp_path, verify)
    assert len(calls) == 2


def test_no_verdict_never_traps_the_agent(tmp_path):
    _store(tmp_path)
    verify, _ = _fake(2, "unsupported construct")
    result = _decide(tmp_path, verify)
    assert "decision" not in result
    assert "unverified" in result["systemMessage"]


def test_block_budget_ends_the_loop(tmp_path):
    _store(tmp_path)
    verify, calls = _fake(1)
    for _ in range(2):
        assert _decide(tmp_path, verify, active=True, max_blocks=2)["decision"] == "block"
    released = _decide(tmp_path, verify, active=True, max_blocks=2)
    assert "decision" not in released
    assert "NOT crash-safe" in released["systemMessage"]
    assert len(calls) == 2


def test_main_without_target_does_not_gate(monkeypatch, capsys):
    monkeypatch.delenv("POWERCUT_TARGET", raising=False)
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    assert stop_gate.main([]) == 0
    assert capsys.readouterr().out == ""


def test_main_prints_hook_json(monkeypatch, tmp_path, capsys):
    _store(tmp_path)
    monkeypatch.setattr(stop_gate, "run_verify", lambda *a, **k: (1, "lost"))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(
        {"cwd": str(tmp_path), "session_id": "x", "stop_hook_active": False})))
    assert stop_gate.main(["--target", "store.py"]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "block"
