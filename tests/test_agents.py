"""Parser, redaction and prompt-assembly behaviour. No network, no sandbox."""
from __future__ import annotations

import pytest

from powercut.agents import feedback, nexus
from powercut.verification.contracts import contract_for


def test_extracts_fenced_python_block():
    reply = "Here you go:\n```python\nimport json\ndef save(r): ...\ndef load(): ...\n```\nDone."
    assert nexus.extract_source(reply).startswith("import json")


def test_prefers_the_block_that_defines_save():
    reply = ("```\nnot code\n```\n"
             "```python\ndef save(records):\n    pass\n```\n")
    assert "def save" in nexus.extract_source(reply)


def test_rejects_a_reply_without_source():
    with pytest.raises(ValueError):
        nexus.extract_source("I could not do that.")


@pytest.mark.parametrize("secret", [
    "fw_BwVQtjxXwJK3MWkcq6Qrg5sEmj3CmNrq5mR2womWupuv",
    "sk-abcdefghijklmnopqrstuvwx",
    "authorization: Bearer abc",
    "api_key = 1234",
])
def test_redacts_credentials(secret):
    assert secret not in nexus.redact(f"before {secret} after")


def test_redaction_keeps_ordinary_text():
    text = "crashed after open_trunc on orders.json at line 16"
    assert nexus.redact(text) == text


def _report_with_failure():
    contract = contract_for("orders")
    return {
        "status": "fail",
        "scenario": {"name": "orders", "notes": contract.notes,
                     "initial": contract.old,
                     "operation": {"kind": "save", "payload": contract.new}},
        "checks": {"functional": {"status": "pass"}},
        "trace": [{"index": 1, "op": "open_trunc", "path": "orders.json", "line": 16},
                  {"index": 2, "op": "write", "path": "orders.json", "bytes": 58, "line": 17}],
        "points": [{
            "point_id": "fp01-0123456789", "status": "fail", "line": 16,
            "event": {"op": "open_trunc", "path": "orders.json"},
            "reason": "restarted application could not read its own storage",
            "recovered": [None, None],
            "lost_records": ["ORD-101", "ORD-102"],
            "attempts": [{"files": {}}],
        }],
    }


def test_counterexample_contains_the_recorded_evidence():
    prompt = feedback.counterexample(_report_with_failure(), "def save(r): ...\n")
    assert "fp01-0123456789" in prompt
    assert "open_trunc" in prompt
    assert "line 16" in prompt
    assert "ORD-101" in prompt
    assert "process crash" in prompt and "not a power-loss test" in prompt
    # The agent is told the contract, never a ready-made patch.
    assert "os.replace" not in prompt
    assert "def save(r): ..." in prompt


def test_counterexample_reports_previous_failed_attempts():
    history = [{"iteration": 1, "summary": {
        "status": "fail",
        "failures": [{"point_id": "fp01-x", "op": "write", "path": "orders.json",
                      "line": 18, "reason": "unreadable", "lost_records": ["a"]}]}}]
    prompt = feedback.counterexample(_report_with_failure(), "code\n", history=history)
    assert "Previous repair attempt 1" in prompt
    assert "fp01-x" in prompt


def test_feedback_does_not_leak_the_heldout_contract():
    from powercut.verification.contracts import HELD_OUT, contract_for as lookup

    prompt = feedback.counterexample(_report_with_failure(), "code\n")
    held = lookup(HELD_OUT)
    for key in held.new:
        assert f'"{key}": "{held.new[key]}"' not in prompt
