"""Parser, redaction and prompt-assembly behaviour. No network, no sandbox."""
from __future__ import annotations

import json

import pytest

from powercut.agents import feedback, nexus
from powercut.verification.contracts import contract_for


def json_dumps(payload) -> str:
    return json.dumps(payload)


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


def test_observed_models_are_attributed_per_message():
    """Nexus Auto routes per request; the gateway names the model on each message."""
    stream = "\n".join([
        json_dumps({"type": "system", "subtype": "init", "model": "auto"}),
        json_dumps({"type": "assistant", "message": {
            "model": "glm-5p3", "usage": {"input_tokens": 100, "output_tokens": 7},
            "content": [{"type": "text", "text": "working"}]}}),
        json_dumps({"type": "assistant", "message": {
            "model": "glm-5p3", "usage": {"input_tokens": 50, "output_tokens": 3},
            "content": [{"type": "text", "text": "more"}]}}),
        json_dumps({"type": "assistant", "message": {
            "model": "deepseek-v4p1-flash-1017-ultrafast",
            "usage": {"input_tokens": 20, "output_tokens": 1},
            "content": [{"type": "text", "text": "done"}]}}),
    ])
    _, telemetry = nexus._collect(stream)
    assert telemetry["model_reported"] == "auto"
    assert telemetry["models_observed"] == {
        "glm-5p3": {"messages": 2, "input_tokens": 150, "output_tokens": 10},
        "deepseek-v4p1-flash-1017-ultrafast": {"messages": 1, "input_tokens": 20,
                                               "output_tokens": 1},
    }


def test_observed_models_stay_empty_when_the_stream_names_none():
    _, telemetry = nexus._collect(json_dumps({"type": "system", "subtype": "init"}))
    assert telemetry["models_observed"] == {}


def test_merge_models_sums_across_calls():
    from powercut.benchmark.runner import _merge_models

    calls = [{"models_observed": {"glm-5p3": {"messages": 1, "input_tokens": 10,
                                              "output_tokens": 2}}},
             {"models_observed": {"glm-5p3": {"messages": 2, "input_tokens": 5,
                                              "output_tokens": 1}}},
             {}]
    assert _merge_models(calls) == {"glm-5p3": {"messages": 3, "input_tokens": 15,
                                               "output_tokens": 3}}


@pytest.mark.parametrize("text", [
    '{"cwd":"/Users/someone/Downloads/fireworks"}',
    '{"memory_paths":"/Users/someone/.claude/projects/x/"}',
    "/home/ci/checkout/powercut",
])
def test_redaction_covers_home_directories(text):
    """Event streams carry absolute paths; evidence must not publish a home dir."""
    cleaned = nexus.redact(text)
    assert "/Users/" not in cleaned and "/home/" not in cleaned
    assert "<home>" in cleaned
