Add a maintenance command to the Powercut CLI: `powercut runs --prune N`.

Repository: this one. Read these first: `powercut/artifacts.py`, `powercut/cli.py`
(the `cmd_runs` function and the `runs` subparser), `tests/test_cli.py`.

Requirements:
- `powercut runs --prune N` deletes old run directories under the artifact store so
  that at most N remain, keeping the newest.
- A run whose `report.json` has a non-empty `summary.failures` list must NEVER be
  deleted regardless of N. Reproducible failures are evidence.
- A run that has a `repair/` directory must never be deleted either; that is the
  only record of an accepted or rejected patch.
- Print a one-line summary of what was removed and what was kept because it is
  evidence, then the normal run listing.
- Default behaviour without `--prune` must be unchanged.
- Keep the existing code style: type hints, no new dependencies, small functions,
  docstrings that say *why* rather than restating the code.
- Add tests to `tests/test_cli.py` covering: pruning keeps the newest N, a run with
  failures survives pruning, and a run with a repair directory survives pruning.
  Use temporary directories; do not touch the real `.powercut` store.

Do not modify anything outside `powercut/artifacts.py`, `powercut/cli.py` and
`tests/test_cli.py`. Do not run git commands. When you are done, reply with a short
summary of what you changed and why.
