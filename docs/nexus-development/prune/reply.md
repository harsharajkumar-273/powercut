I'll read the three files first.
Now I'll add the prune logic to `artifacts.py`.
Now wire it into the CLI.
Now add the tests.
I can't execute the test suite with the tools available in this session, so the tests are written but unverified — run `pytest tests/test_cli.py` to confirm.

Summary of changes:

- **`powercut/artifacts.py`** — added `_is_evidence()` (a run with a non-empty `summary.failures` or a `repair/` directory) and `prune(keep)`, which deletes the oldest ordinary runs so at most `keep` remain, computed from newest-first name order (same ordering `index()` uses). Evidence runs are excluded from the count entirely, so they survive any N, including 0.
- **`powercut/cli.py`** — `cmd_runs` now prunes first when `--prune N` is given, printing a one-line summary (count removed, count kept as evidence) before the normal listing; without the flag, behaviour is unchanged. Added `--prune N` to the `runs` subparser with a help string documenting the evidence guarantee.
- **`tests/test_cli.py`** — three tests that monkeypatch `artifacts.RUNS` to a temp directory and drive `cmd_runs` end-to-end: newest N survive, a failing run survives, and a run with a `repair/` directory survives `--prune 0`. The real `.powercut` store is never touched.