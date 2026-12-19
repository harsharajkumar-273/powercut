# Roadmap

What works today, what is deliberately next, and what is explicitly out of scope.
Each next item states what it would prove and what it still would not.

## Done now

| Capability | State | Where |
| --- | --- | --- |
| ptrace tracer on Linux (x86-64, aarch64) | works | [`powercut/engine/tracer.py`](powercut/engine/tracer.py) |
| Boundary discovery and source-line attribution | works | `trace[].line` in any report |
| Deterministic replay and `SIGKILL` at boundary N | works | `points[].attempts`, `points[].reproducible` |
| Two fresh restarts per boundary, agreement required | works | `points[].recovered` |
| Independent contract oracle | works | [`powercut/verification/oracle.py`](powercut/verification/oracle.py) |
| Coverage self-check for untraced changes | works | `checks.coverage` |
| Docker sandbox, no network, one mount, image pinned by fingerprint | works | [`powercut/sandbox.py`](powercut/sandbox.py) |
| Recorded artifacts and single-command replay | works | `powercut reproduce <run> --point <id>` |
| Control suite with independent expectations | works | `powercut suite`, [`fixtures/manifest.json`](fixtures/manifest.json) |
| Upstream TinyDB 4.8.2 storage-layer reproduction | works | [`fixtures/tinydb/store.py`](fixtures/tinydb/store.py) |
| Upstream TinyFlux 1.3.1 storage-layer reproduction | works | [`fixtures/tinyflux/store.py`](fixtures/tinyflux/store.py) |
| Claude Code Stop hook gate + fresh-folder demo | works | [`powercut/stop_gate.py`](powercut/stop_gate.py), [`scripts/foreign_demo.sh`](scripts/foreign_demo.sh) |
| Nexus repair loop with held-out re-verification | works | [`powercut/agents/repair.py`](powercut/agents/repair.py) |
| Paired benchmark with a shared verifier | works | [`powercut/benchmark/runner.py`](powercut/benchmark/runner.py) |
| Dashboard API and live campaign streaming | works | [`powercut/api/app.py`](powercut/api/app.py) |
| CI workflow (unit, engine, image build) | written, not yet run on a remote | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |

See [PROGRESS.md](PROGRESS.md) for the measured results behind each row.

## Next, in scope

### 1. Power-loss fault model via device-level simulation

Today the model is a process crash; page cache and device caches survive, so a
single completed `write` cannot be lost and a missing `fsync` cannot be detected.

Scope: run the data directory on a filesystem whose persistence is mediated by a
simulated device, so that a "power cut" drops unflushed writes and can expose
reordering at the device boundary. The engine's boundary identification, contract
and oracle stay as they are; what changes is what a boundary means and which
syscalls become observable.

Acceptance: a fixture that omits `fsync` before `rename` is detected as losing an
acknowledged save, and the current controls keep their verdicts.

Not proven by it: torn sectors, media errors, filesystem journal replay under
real hardware, or any device behaviour not implemented in the simulation. This
remains a model, and the report must keep saying so.

### 2. More interface shapes

Today recovery is all-or-nothing whole-snapshot replacement. Append-only logs,
multi-file records, and stores with an internal recovery pass cannot be expressed.

Scope: a contract vocabulary that can describe a sequence of acknowledged
operations and the states a restart may observe between them, plus adapters that
let a target declare which files belong to which logical record.

Acceptance: an append-only log with a torn tail is judged correct when the prefix
is complete and the torn record is discarded, and incorrect when the tear is
exposed to `load()`.

Not proven by it: correctness of the application's business logic, only of its
durability under the stated contract.

### 3. Multi-process and threaded writers

Today `clone`/`fork` raise `Unsupported`, because ordering two children's
operations is not something the current tracer can do honestly.

Scope: follow all threads and children of the traced process, order their
persistence operations into one global sequence, and replay that sequence at each
prefix. Concurrency bugs (two writers interleaving) would then be testable rather
than out of scope.

Acceptance: a two-writer fixture built on a lock is cleared; one without a lock
fails at an interleaving the engine finds.

Not proven by it: real distributed concurrency, or races that need preemption at
instruction granularity.

### 4. CI gating on a repository

The engine is a command with an exit code; using it as a gate on a real project is
a separate piece of work.

Scope: a repository-level configuration that maps a project's data directory and
its `save`/`load` module to a target, runs `powercut verify` on the scenarios that
matter, caches the engine image, and publishes the report as a CI artifact. The
existing workflow already demonstrates the pattern on the fixtures; this is the
step from fixtures to a user's code.

Acceptance: a pull request that introduces an in-place rewrite is blocked by the
check, with the failing boundary, source line and lost records linked from the CI
output.

Not proven by it: that every persistence bug in the repository is caught — see the
coverage self-check, which reports blind spots instead of hiding them.

### 5. Agent hook enforcement

Today the repair loop is a real command with real recorded evidence, and it is
described as exactly that: `oneshot` mode is safe because the agent has no tools,
not because a hook stops it. A Claude Code Stop hook now gates *finishing*
(`powercut.stop_gate`, see docs/claude-code-gate.md); what is still missing is a
guard on the agent's *tool calls*.

Scope: an enforcement point in the agent's own execution path that refuses any
tool call capable of writing to the repository or reading verification inputs,
with the refusal recorded as evidence. That would let `tools` mode be used without
relying on the operator's discipline.

Acceptance: a candidate that tries to edit the oracle or read the held-out
scenario is blocked and the attempt appears in the run artifacts.

Not proven by it: that a determined agent cannot influence the verdict through its
answer text — which is exactly why every candidate is still re-verified from
scratch.

## Explicitly out of scope

- Replacing unit tests, integration tests, or a type checker. Powercut answers one
  question: what does a restart observe after an interruption at each persistence
  boundary.
- Distributed consensus, database engines with their own WAL recovery, and
  cloud-managed storage. Those carry their own models and their own evidence.
- Being a sandbox for untrusted code. The container isolates the engine from the
  host; it is not a hostile-code containment service.
- Claims about which backend model Nexus Auto used, or why. Recorded aliases and
  usage only.
