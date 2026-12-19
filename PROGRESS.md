# Progress

Living record of what exists, what was measured, and what is still open. All
numbers below come from artifacts in `.powercut/`; nothing here is projected.

Last updated: 2026-12-19, after the TinyFlux 1.3.1 reproduction, `sendfile`
modelling, and the foreign-folder Stop hook demo.

## Working now

| Area | State | Evidence |
| --- | --- | --- |
| ptrace tracer (Linux, x86-64 + arm64) | works | 8 tracer tests, `tests/test_tracer.py` |
| Boundary discovery + source attribution | works | `trace[].line` in any report |
| Deterministic replay and SIGKILL at boundary N | works | per-point `attempts`, `reproducible: true` |
| Fresh-process restart + two-read agreement | works | `points[].recovered` |
| Independent contract oracle | works | `tests/test_contracts.py` |
| Coverage self-check (blind-spot detection) | works | `checks.coverage` |
| Artifacts + single-command reproduction | works | `powercut reproduce <run> --point <id>` |
| Host CLI (scan/verify/suite/reproduce/report/runs/doctor/repair/benchmark/serve/selfcheck) | works | `python -m powercut --help` |
| Docker sandbox (no network, one mount, no socket) | works | every run in this repo ran through it |
| Nexus repair loop with independent re-verification | works | `.powercut/runs/*/repair/summary.json` |
| Held-out verification for every accepted patch | works | `repair/iteration-*/verification.json` |
| Paired benchmark (baseline vs Powercut) | works | `.powercut/bench-*/results.{json,csv}` |
| FastAPI + SSE, live campaigns | works | `powercut serve` |
| React dashboard (8 views, live scan SSE) | works | `frontend/`, `powercut serve` |
| Guided "The story" landing view | works | `frontend/src/views/Story.tsx` |
| `powercut routes` — observed Nexus routing | works | `powercut routes`, 82 calls |
| CI (unit, engine, docker image) | written, not yet run on GitHub | `.github/workflows/ci.yml` |
| Example application with its own passing suite | works | `examples/order_desk` (6 pytest tests pass; Powercut fails it at `open_trunc`) |
| Benchmark base-rate mode (`--generate-only`, `--samples`, Wilson interval) | works | `powercut benchmark` flags |
| `runs --prune N` (written by the Nexus agent) | works | `tests/test_cli.py`, `docs/nexus-development/prune/` |
| Recovery-rewrite reporting + bounded tracer teardown | works | `report.observation`, `tests/test_engine_integration.py` |
| Claude Code Stop hook (`powercut.stop_gate`) | works | `tests/test_stop_gate.py`, `docs/claude-code-gate.md` |
| Stop hook on a fresh folder outside the repo | works | `scripts/foreign_demo.sh`, run 2026-12-19 |
| Second upstream reproduction: TinyFlux 1.3.1 CSVStorage | works | `fixtures/tinyflux/`, `evidence/runs/tinyflux-shrink/` |
| `sendfile(2)` modelled as a write boundary | works | `powercut/engine/tracer.py`, `docs/fault-model.md` |

## Measured results

### Control suite — 20/20 campaigns matched their independent expectation

`python -m powercut suite` (Docker sandbox), re-run after the `sendfile` tracer
change and the TinyFlux fixture (10 targets × `orders`/`shrink`, repeats = 2,
2026-12-19). An earlier extended run over `ledger` and `unicode` (20/20) is
reported after this table and predates the `observation` field.

| target | scenario | boundaries | failing | verdict |
| --- | --- | --- | --- | --- |
| unsafe_json | orders | 3 | 1 | fail (as expected) |
| unsafe_json | shrink | 3 | 1 | fail (as expected) |
| self_repairing (control) | orders | 6 | 0 | pass (measured) |
| self_repairing (control) | shrink | 6 | 0 | pass (measured) |
| atomic_json | orders | 5 | 0 | pass |
| atomic_json | shrink | 5 | 0 | pass |
| sqlite_store | orders | 23 | 0 | pass |
| sqlite_store | shrink | 23 | 0 | pass |
| tinydb 4.8.2 | orders | 6 | 0 | pass (measured, not asserted) |
| tinydb 4.8.2 | shrink | 6 | 2 | fail (as expected) |
| tinyflux 1.3.1 | orders | 6 | 0 | pass (measured, not asserted) |
| tinyflux 1.3.1 | shrink | 13 | 6 | fail (as expected) |
| nexus_orders (agent-written) | orders | 5 | 0 | pass |
| nexus_orders (agent-written) | shrink | 5 | 0 | pass |
| order_desk (example app) | orders | 3 | 1 | fail (as expected) |
| order_desk (example app) | shrink | 3 | 1 | fail (as expected) |
| dbm_dumb (stdlib `shelve`) | orders | 17 | 9 | fail (as expected) |
| dbm_dumb (stdlib `shelve`) | shrink | 17 | 6 | fail (as expected) |
| shelve + gdbm | orders | 0 | 0 | unsupported (shared mmap) |
| shelve + gdbm | shrink | 0 | 0 | unsupported (shared mmap) |

| target | scenario | boundaries | failing | verdict |
| --- | --- | --- | --- | --- |
| unsafe_json | orders | 3 | 1 | fail (as expected) |
| unsafe_json | shrink | 3 | 1 | fail (as expected) |
| self_repairing (new control) | orders | 6 | 0 | pass (measured) |
| self_repairing (new control) | shrink | 6 | 0 | pass (measured) |
| atomic_json | orders | 5 | 0 | pass |
| atomic_json | shrink | 5 | 0 | pass |
| sqlite_store | orders | 23 | 0 | pass |
| sqlite_store | shrink | 23 | 0 | pass |
| tinydb 4.8.2 | orders | 6 | 0 | pass (measured, not asserted) |
| tinydb 4.8.2 | shrink | 6 | 2 | fail (as expected) |
| nexus_orders (agent-written) | orders | 5 | 0 | pass |
| nexus_orders (agent-written) | shrink | 5 | 0 | pass |
| order_desk (example app) | orders | 3 | 1 | fail (as expected) |
| order_desk (example app) | shrink | 3 | 1 | fail (as expected) |
| dbm_dumb (stdlib `shelve`) | orders | 17 | 9 | fail (as expected) |
| dbm_dumb (stdlib `shelve`) | shrink | 17 | 6 | fail (as expected) |
| shelve + gdbm | orders | 0 | 0 | unsupported (shared mmap) |
| shelve + gdbm | shrink | 0 | 0 | unsupported (shared mmap) |

Legacy table, kept for the boundary counts it recorded before these changes:

| target | scenario | boundaries | failing | verdict |
| --- | --- | --- | --- | --- |
| unsafe_json | orders | 3 | 1 | fail (as expected) |
| unsafe_json | shrink | 3 | 1 | fail (as expected) |
| atomic_json | orders | 5 | 0 | pass |
| atomic_json | shrink | 5 | 0 | pass |
| sqlite_store | orders | 23 | 0 | pass |
| sqlite_store | shrink | 23 | 0 | pass |
| tinydb 4.8.2 | orders | 6 | 0 | pass (measured, not asserted) |
| tinydb 4.8.2 | shrink | 6 | 2 | fail (as expected) |
| nexus_orders (agent-written) | orders | 5 | 0 | pass |
| nexus_orders (agent-written) | shrink | 5 | 0 | pass |

Extended scenarios:

| target | ledger (~30 KB) | unicode |
| --- | --- | --- |
| unsafe_json | 6 boundaries, **4 failing** (torn writes) | 3 boundaries, 1 failing |
| atomic_json | 8 boundaries, 0 failing | 5 boundaries, 0 failing |
| sqlite_store | 63 boundaries, 0 failing | 23 boundaries, 0 failing |
| tinydb 4.8.2 | 6 boundaries, 0 failing (growth) | 6 boundaries, **2 failing** (shorter snapshot) |
| nexus_orders | 8 boundaries, 0 failing | 5 boundaries, 0 failing |

The `ledger` case is why the large scenario exists: a 30 KB snapshot is written in
several `write(2)` calls, so the unsafe writer now fails at four boundaries instead
of one. No control changed verdict between scenarios except where the fault model
predicts it.

First vertical slice, `unsafe_json` / `orders`: the operation issues three
persistence syscalls (`open_trunc`, `write`, `close`). Killing at `open_trunc`
(source line 16) leaves an empty file; both previously committed records
(`ORD-101`, `ORD-102`) are unrecoverable. Killing after `write` survives, because
one completed write(2) is atomic with respect to a process kill — reported as a
pass, not hidden.

Instrumentation overhead, across 86 recorded campaigns: 1.4×–4.4× in Docker
(median 2.1×), 2.6×–5.9× with `--sandbox local` (median 3.4×); untraced save
0.02–0.08 s. Recorded per run in `timing.overhead_ratio`.

Second upstream case: TinyFlux 1.3.1 (`CSVStorage`, PyPI wheel pinned by sha256;
203 GitHub stars, ~2.1k downloads/month, README claiming it "consistently writes
atomically to file"). Its `update()`/`remove()` rewrite the live CSV through a
temporary file and `shutil.copy()` — the copy opens the destination with `'wb'`,
truncating it before the replacement arrives. On `shrink` (one record updated, one
deleted) 6 of 13 boundaries lose committed data: `open_trunc` leaves an **empty
store**, and the four boundaries after the first rewrite leave a state that is
neither old nor new. On `orders` (one insert, the append path) all 6 boundaries
pass. Finding it required modelling `sendfile(2)` in the tracer, which had
previously reported the campaign `unsupported`; that fix is kept.

Real upstream case: TinyDB 4.8.2 (`JSONStorage`, PyPI wheel pinned by sha256).
On the `shrink` scenario, killing right after the in-place `write` leaves a
complete new JSON object followed by the stale tail of the previous one, so the
store cannot be parsed and the previous snapshot is gone. This is a reproduction
of the documented in-place-rewrite risk (TinyDB #467) at the storage layer, not
a claim about TinyDB's documented guarantees.

### Field study: real libraries

| target | boundaries | losing committed data | notes |
| --- | --- | --- | --- |
| `unsafe_json` | 3 | 1 | minimal control |
| `dbm_dumb` (stdlib `shelve` + `dbm.dumb`) | 17 | 8–9 | 3 unreadable, 6 restart as an **empty** store |
| `tinydb` 4.8.2 (PyPI wheel, sha256 pinned) | 6 | 2 | stale tail on the shrink path |
| `tinyflux` 1.3.1 (PyPI wheel, sha256 pinned) | 13 | 6 | 2 leave an **empty** store; 4 an intermediate mixture; `orders` (append path) 6/6 pass |
| `shelve` + `gdbm` | — | — | `unsupported`: shared mmap, outside the fault model |

`dbm.dumb` is not perfectly deterministic: across three runs the trace was 16 or 17
operations and the failing count was 8 or 9, because its `.bak`/`.dir` rewrite
schedule varies. The engine reports within-run disagreement as `inconclusive`, the
`reproduce` command detects across-run drift, and the number is quoted as a range
rather than a point. `gdbm` is reported as `unsupported` on purpose: it maps the
database with `MAP_SHARED`, so a process kill cannot tear it and judging it here
would be a false verdict.

### Nexus repair loop

`powercut repair <run>` on the unsafe writer, run twice with different samples:

- first run: iteration 1 returned a candidate the verifier would not certify (it
  left boundaries non-deterministic); iteration 2 was accepted on both the public
  and the held-out scenario — 2 iterations, $0.100;
- later run on the same target: accepted in **1 iteration for $0.041**.

Model alias `auto`, no tools, costs as reported by the harness. Both summaries are
in `repair/summary.json`; the variance is sampling and is reported rather than
averaged away.

### Benchmark

Pooled over 5 benchmark runs (`python scripts/pool_benchmarks.py`):

| | count |
| --- | --- |
| generation attempts | 44 |
| usable modules | 40 |
| replies with no code (recorded) | 4 |
| functional failures | 0 |
| **crash-unsafe despite passing functional tests** | **2 of 40 (5.0%)** |
| 95% Wilson interval | 1.4% – 16.5% |
| baseline arm | n=8 · 7 pass · 1 unsupported · repaired 1 · $3.02 total ($0.38/arm) |
| Powercut arm | n=10 · 9 pass · 1 unsupported · repaired 2 · $5.28 total ($0.53/arm) |

Sensitivity check (`scripts/rescore.py`, 116 campaigns, no inference cost): the same
40 generated modules re-scored under `ledger` (~30 KB, several writes per save) and
`shrink` (shorter replacement) produced **the same two unsafe modules and no others**.
The verdict is stable across workload size, so the 5% is not an artefact of a small
payload. The 18 agent-patched modules re-scored to 0 unsafe and 1 inconclusive.

Honest reading: the central hypothesis is supported weakly (5%, wide interval). The
repair differentiation is **not** supported by this data: with a comparable review
budget and no counterexample, the same harness fixed the one failure it was shown.
What the counterexample buys is evidence and enforcement, not capability.

## Bugs found in Powercut itself (kept, because they were real)

1. Replay prefix included report-only fields, so every replay "diverged" — fixed
   by keeping the raw event sequence separate from the annotated report copy.
2. An `O_CLOEXEC` descriptor was handed to the child at fd 3; `dup2(fd, fd)` is a
   no-op and the annotation channel was closed on exec — fixed with explicit
   `set_inheritable`.
3. On Docker Desktop for macOS, procfs reports bind-mounted files through the
   dentry the mount came from, so file-open events were silently dropped (a false
   negative: fewer crash points, false pass). Fixed by accepting every dentry
   prefix of the app directory, and by adding the coverage self-check.
4. A module that wrote next to `__file__` fell outside the traced directory and
   was reported unsupported. Fixed by placing the module inside the application
   directory, so its own directory is in scope.
5. `summary.counts` mixed boundary verdicts with internal check verdicts, so the
   count line disagreed with the crash matrix. Boundary counts and check counts are
   now separate fields; the campaign status still considers both.
6. An earlier revision left dead modules (`powercut/engine.py`, `tracer.py`,
   `worker.py`, `nexus.py`, `contracts.py`, `benchmark.py`) beside the packages
   that replaced them. Removed; nothing imported them.
7. `sendfile(2)` was rejected as outside the fault model, so the first TinyFlux
   campaign came back `unsupported`. It is a write into the file behind `out_fd`
   at that descriptor's current position; it is now reported as a `sendfile`
   boundary with the byte count. The gap was visible as `unsupported` before the
   fix, never as a pass.

## Remote CI

Pushed to a private GitHub repository (owner's choice) and the workflow is green
there: unit, engine (native Linux ptrace, pinned with `POWERCUT_SANDBOX=local`) and
the Docker-image job, run 49618372362. The first remote run failed and earned its
keep: `auto` silently chose the container on a Docker-capable runner, and in
container mode the engine's `report.json` is root-owned, so annotating it raised
`EACCES` for the invoking user. Both are fixed; the second run is green.

## Presentation fixes after review

Four published inconsistencies were reported and all four were real: the generation
study is 44 attempts over 16 tasks (not one per task, and the two unsafe modules came
from tasks that also produced safe code), the quoted repair transcript was not the
run in the evidence bundle (both runs are now published), the checklist still claimed
zero commits and no committed evidence, and "a crash during any save" overstated a
single fatal window. The CI workflow also had a defect that would have failed its
first remote run (`selfcheck --local` is not a flag; it is `--sandbox local`) and the
README advertised the same non-existent flag. Both fixed, and the whole job list was
re-validated in Linux before any push.

## Nexus routing, as observed

`nexus model list --json` reports `count: 1` (`auto`); requesting a specific id
fails with "isn't in this account's model list". The *served* model is still
reported by the gateway on every assistant message, so `powercut routes` aggregates
it from the recorded event streams (no inference, 82 calls, 259 messages):

| served model | share | calls | cost (apportioned) |
| --- | --- | --- | --- |
| `deepseek-v4p1-flash-1017-ultrafast` | 62.2% | 49 | $9.19 |
| `glm-5p3` | 32.8% | 28 | $3.33 |
| `deepseek-v4p1-flash-1214-ultrafast` | 5.0% | 7 | $0.33 |

One pruning task (32 s, $0.38) was served by all three. Cost is apportioned by
message share because the harness reports cost per requested alias. A per-model
*quality* comparison is not possible on this account, and no routing rationale is
claimed.

## Known limitations

See `docs/limitations.md`. Headlines: process-crash model only (no power loss),
one interface shape (whole-snapshot replacement), single process and single
writer, local filesystem only, the tracer is not a sandbox, small samples.

## Open items

- Frontend build and the five required views: done, verified against the live API.
- `docs/nexus-development.md` — the required log of what the agent wrote.
- Full 10–12 task benchmark: running; results land in `.powercut/bench-*`.
- A second genuine upstream reproduction: done 2026-12-19 — TinyFlux 1.3.1
  `CSVStorage`, 6 of 13 boundaries fail on `shrink` (see `docs/upstream.md`).
  No upstream issue filed; the claim is scoped to Powercut's contract.
- Native hook enforcement for the agent loop (today it is a real command, and it
  is described as such — never as an enforced hook).
- Submission video and README numbers.

## Next milestone

Freeze the benchmark, publish the dashboard, record the 90-second demo, and
complete the submission checklist.
