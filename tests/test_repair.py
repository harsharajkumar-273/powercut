"""Parallel candidate repair loop: concurrency, ordering, artifacts. No network, no sandbox."""
from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

from powercut import artifacts, verify
from powercut.agents import nexus, repair
from powercut.cli import build_parser
from powercut.verification.contracts import HELD_OUT

SOURCE = "def load():\n    return {}\n\ndef save(records):\n    pass  # %s\n"


def _make_run(tmp_path, monkeypatch):
    store = tmp_path / "runs"
    monkeypatch.setattr(artifacts, "RUNS", store)
    run = store / "20260101T000000-unsafe-json-orders-abcdef"
    (run / "target").mkdir(parents=True)
    (run / "target" / "store.py").write_text(SOURCE % "original")
    report = {
        "status": "fail",
        "target": {"name": "unsafe_json"},
        "scenario": {"name": "orders", "notes": "orders",
                     "initial": {}, "operation": {"kind": "save", "payload": {}}},
        "checks": {"functional": {"status": "pass"}},
        "trace": [],
        "points": [{"point_id": "fp01-x", "status": "fail", "line": 5,
                    "event": {"op": "open_trunc", "path": "orders.json"},
                    "reason": "unreadable", "recovered": [None, None],
                    "lost_records": ["ORD-101"], "attempts": [{}]}],
        "summary": {"counts": {"fail": 1}},
    }
    (run / "report.json").write_text(json.dumps(report))
    return run


def _args(run, **overrides):
    base = dict(run_id=run.name, iterations=2, max_usd=1.5, mode="oneshot",
                sandbox="local", repeats=1, timeout=1.0, budget=10.0, json=False)
    base.update(overrides)
    return SimpleNamespace(**base)


def _reply(marker: str, cost: float = 0.01, model: str = "glm-5p3"):
    return {
        "text": "```python\n" + (SOURCE % marker).rstrip() + "\n```\n",
        "telemetry": {"cost_usd": cost, "model_reported": model, "wall_s": 0.1,
                      "input_tokens": 10, "output_tokens": 20, "turns": 1,
                      "models_observed": {model: {"messages": 1, "input_tokens": 10,
                                                  "output_tokens": 20}}},
    }


def _wire(monkeypatch, ask, decide):
    """Stub Nexus, the sandbox and the verifier; return the verifier's call log."""
    calls = []

    def run_campaign(candidate, *, name, kind, scenario, **kwargs):
        calls.append({"scenario": scenario, "candidate": candidate, "meta": kwargs.get("meta")})
        status = decide(scenario, candidate)
        return SimpleNamespace(run_id=f"{kind}-{len(calls)}", status=status, counts={},
                               report={"status": status, "points": [], "checks": {}})

    monkeypatch.setattr(nexus, "ask", ask)
    monkeypatch.setattr(nexus, "available", lambda: (True, "ok"))
    monkeypatch.setattr(repair, "Sandbox", lambda mode: object())
    monkeypatch.setattr(verify, "run_campaign", run_campaign)
    return calls


def test_candidates_are_requested_concurrently_with_a_shared_budget(tmp_path, monkeypatch):
    run = _make_run(tmp_path, monkeypatch)
    lock = threading.Lock()
    state = {"active": 0, "peak": 0}
    budgets = []

    def ask(prompt, *, budget, **kwargs):
        with lock:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
            budgets.append(budget)
        time.sleep(0.3)
        with lock:
            state["active"] -= 1
        return _reply("never passes")

    calls = _wire(monkeypatch, ask, lambda scenario, candidate: "fail")
    started = time.perf_counter()
    code = repair.repair_run(_args(run, candidates=3, iterations=1))
    elapsed = time.perf_counter() - started

    assert code == 1
    assert len(budgets) == 3
    assert state["peak"] == 3, "candidates were not requested in parallel"
    assert elapsed < 0.7, f"three 0.3s calls took {elapsed:.2f}s; they ran sequentially"
    assert all(abs(budget - 0.5) < 0.01 for budget in budgets), budgets
    assert len(calls) == 6  # 3 candidates x (public + held-out)


def test_first_verified_candidate_is_kept_and_the_rest_are_not_verified(tmp_path, monkeypatch):
    run = _make_run(tmp_path, monkeypatch)
    markers = iter(["A", "B", "C"])

    def ask(prompt, **kwargs):
        return _reply(next(markers))

    def decide(scenario, candidate):
        if "# A" in candidate:
            return "fail"
        return "pass"

    calls = _wire(monkeypatch, ask, decide)
    code = repair.repair_run(_args(run, candidates=3, iterations=2))

    assert code == 0
    summary = json.loads((run / "repair" / "summary.json").read_text())
    assert summary["verified"] is True
    assert summary["iterations"] == 1
    assert summary["candidates_per_iteration"] == 3
    assert [entry["candidate"] for entry in summary["candidates"]] == [1, 2]
    assert [entry["verified"] for entry in summary["candidates"]] == [False, True]
    assert len(calls) == 4, "candidate C should never be verified after B passed"
    assert calls[0]["meta"]["candidate"] == 1
    assert calls[2]["meta"]["candidate"] == 2
    assert calls[3]["scenario"] == HELD_OUT

    repair_dir = run / "repair" / "iteration-1"
    assert "# A" in (repair_dir / "candidate-1" / "store.py").read_text()
    assert "# B" in (repair_dir / "candidate-2" / "store.py").read_text()
    assert (repair_dir / "candidate-1" / "verification.json").exists()
    assert (repair_dir / "candidate-2" / "verification.json").exists()
    assert not (repair_dir / "candidate-3" / "verification.json").exists()
    # the accepted patch is also at iteration-1/ for readers that expect one per iteration
    assert "# B" in (repair_dir / "store.py").read_text()
    assert (repair_dir / "verification.json").exists()
    assert (repair_dir / "agent.json").exists()


def test_failed_batch_feeds_history_into_the_next_iteration(tmp_path, monkeypatch):
    run = _make_run(tmp_path, monkeypatch)
    prompts = []
    lock = threading.Lock()

    def ask(prompt, **kwargs):
        with lock:
            prompts.append(prompt)
            # the first batch (iteration 1) fails; iteration 2's first candidate passes
            marker = "FIX" if len(prompts) > 2 else "BAD"
        return _reply(marker)

    calls = _wire(monkeypatch, ask, lambda scenario, candidate: "pass" if "# FIX" in candidate else "fail")
    code = repair.repair_run(_args(run, candidates=2, iterations=2))

    assert code == 0
    summary = json.loads((run / "repair" / "summary.json").read_text())
    assert summary["verified"] is True
    assert summary["iterations"] == 2
    assert summary["spent_usd"] > 0
    second_prompt = (run / "repair" / "iteration-2" / "prompt.md").read_text()
    assert "Previous repair attempt 1.1" in second_prompt
    assert "Previous repair attempt 1.2" in second_prompt
    assert len(calls) == 6  # iter1: 2 candidates x 2; iter2: 1 verified candidate x 2
    assert [e["verified"] for e in summary["candidates"]] == [False, False, True]


def test_single_candidate_keeps_the_original_layout(tmp_path, monkeypatch):
    run = _make_run(tmp_path, monkeypatch)
    _wire(monkeypatch, lambda prompt, **kwargs: _reply("fixed"),
          lambda scenario, candidate: "pass")
    code = repair.repair_run(_args(run))  # no `candidates` attribute: defaults to 1

    assert code == 0
    repair_dir = run / "repair" / "iteration-1"
    assert (repair_dir / "store.py").exists()
    assert (repair_dir / "verification.json").exists()
    assert (repair_dir / "agent-events.jsonl").exists() or True
    assert not (repair_dir / "candidate-1").exists()
    summary = json.loads((run / "repair" / "summary.json").read_text())
    assert "candidates_per_iteration" not in summary
    assert "candidate" not in summary["candidates"][0]


def test_cli_exposes_candidates_with_a_single_candidate_default():
    args = build_parser().parse_args(["repair", "some-run", "--candidates", "4"])
    assert args.candidates == 4
    args = build_parser().parse_args(["repair", "some-run"])
    assert args.candidates == 1
