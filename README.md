# Powercut

**Your AI wrote the code. We crash it before your users do.**

Powercut interrupts a Python application at every persistence boundary it can
find, restarts it in a fresh process, and checks an independent contract: did the
data that was already committed survive? When it did not, it hands a deterministic
counterexample to a coding agent connected through Fireworks Nexus, then verifies
the agent's patch itself — the agent cannot mark its own homework.

```
$ powercut scan --target unsafe_json

POWERCUT unsafe_json · scenario orders · fixture
▸ committing the initial state
▸ running the operation uninterrupted
▸ discovering persistence boundaries
  discovered 3 persistence boundaries · 1.9× one save
▸ interrupting every boundary
      FAIL     fp01-e9079d328f · 2 records lost
      PASS     fp02-08feb2a390
      PASS     fp03-aed594d072

    FAIL      20261215T060218-unsafe-json-orders-abb12d
target                unsafe_json (fixture) · sha256 abb12d311d6f
scenario              orders · 2 committed records → 3
boundaries            3 passed · 1 failed · 0 unsupported · 0 inconclusive
matrix                ✗··  3 boundaries
ordinary tests        passing
instrumentation       1.92× one save (0.0835s → 0.1604s)

  fp01-e9079d328f  crashed after open_trunc on orders.json (line 16)
  reason  restarted application could not read its own storage
  lost    ORD-101, ORD-102
  after restart [null, null]
  reproduce   powercut reproduce 20261215T060218-unsafe-json-orders-abb12d --point fp01-e9079d328f
```

The application above passes every test its developers wrote. It still silently
destroys two committed customer orders.

### What Powercut is, in three lines

1. **A verifier, not a linter.** It kills the process at a real syscall boundary and
   judges what a restart actually recovers. No heuristics, no source inspection.
2. **A gate, not a suggestion.** A persistence change is not done until the campaign
   passes — including a held-out scenario the author never saw.
3. **A counterexample generator.** Every failure carries the operation trace, the
   source line, the bytes on disk at the crash, and a one-line command that
   reproduces it.

It is deliberately not a static analyser, not a traffic simulator, and not a
power-loss test (see [the fault model](docs/fault-model.md)).

## Why this exists

Coding agents are good at writing code that satisfies tests, and tests do not run
between `open(path, "w")` and the first `write`. A generated store can pass a
round-trip test all day and still lose data when the process dies mid-update — the
class of defect that shows up first in production, at the worst moment.

Powercut is the missing test: crash the process at each persistence operation,
restart it, and check what a real user would see.

## Install

```bash
git clone <this repo> && cd powercut
python -m pip install -e .            # needs Python 3.11+
docker info                           # the engine runs in a Linux container
python -m powercut doctor             # checks python, docker, fixtures, Nexus
```

The engine needs Linux (ptrace + procfs). On macOS it runs inside a Docker
container that gets one writable directory, no network and no Docker socket. On
Linux, pass `--sandbox local` to skip the container.

## Quick start

```bash
python -m pytest examples/order_desk -q         # 6 passed — an ordinary app
python -m powercut scan --target order_desk     # the same app, one save interrupted: 2 orders lost
python -m powercut scan --target unsafe_json    # the minimal version of that defect
python -m powercut scan --target atomic_json    # the same test on a correct writer
python -m powercut suite                        # every control, checked against its expectation
python -m powercut reproduce <run-id>           # replay a recorded campaign
python -m powercut repair <run-id>              # agent patch + independent verification
python -m powercut benchmark --tasks 5 --turns 2
python -m powercut serve                        # dashboard on 127.0.0.1:8000
python -m powercut routes                       # which Fireworks model served each call
```

The dashboard opens on **The story**: one scroll from "a functional test passes" to
"this is the boundary that loses data" to "the Nexus agent's patch, verified" — every
figure read from the selected run's artifacts. The Timeline, Crash matrix, Repair
workspace, Before/after and Benchmark views are where a technical reader drills in.

A target is any Python module with:

```python
save(records: dict[str, str]) -> None   # replace the whole saved snapshot
load() -> dict[str, str]                # return it; {} before the first save
```

## How it works

```text
host                                  disposable Linux container
┌──────────────────────────┐          ┌──────────────────────────────────────────┐
│ powercut <command>       │  docker  │ powercut.engine.runner                   │
│  · resolves the target   │ ───────▶ │  1 seed: commit the initial state        │
│  · writes run artifacts  │   /run   │  2 prove the seed round-trips            │
│  · streams engine events │ ◀─────── │  3 functional run (no fault injection)   │
│  · stores the report     │  JSONL   │  4 discovery: trace persistence syscalls │
└──────────────────────────┘          │  5 for each boundary: reset → replay →   │
        │                             │    SIGKILL → restart twice → judge       │
        │                             │  6 coverage self-check, then verdict     │
        │                             └──────────────────────────────────────────┘
        │
        ├──▶ .powercut/runs/<run-id>/report.json   (evidence, artifacts, reproducer)
        ├──▶ fastapi + SSE  ──▶  react dashboard
        └──▶ agents/repair  ──▶  Fireworks Nexus (Claude Code, auto routing)
                                    ▲                              │
                                    └──── counterexample ──────────┘
                                          re-verified from scratch
```

The tracer stops the target at every syscall entry and exit
(`PTRACE_GET_SYSCALL_INFO`), keeps only successful file operations inside the
application directory, and on replay kills the process with `SIGKILL` exactly at
the Nth such operation. Boundary identifiers are content hashes of the recorded
event prefix, so a failing boundary keeps the same name across runs and a patch
that changes the operation sequence is retraced and re-tested against its new
boundaries.

Python source attribution comes from an append-only annotation file written by
the target and interleaved with the tracer's own records: the child is stopped
while the tracer appends, so the ordering is exact and a boundary maps to a line
instead of a bare syscall number.

## What is verified

A contract is not "the file parses". For whole-snapshot replacement:

- after an interruption, a restart must observe **exactly** the previous snapshot
  or **exactly** the new one — never a mixture, never a stale suffix, never empty;
- two independent restarts must agree;
- a `save()` that returned normally must be the state a restart observes;
- records the acknowledged operation deleted must not come back;
- recovery must not modify storage (a reader that rewrites is a bug);
- every file that changed must have been traced, or the run cannot pass.

Verdicts are `pass`, `fail`, `unsupported` and `inconclusive`, counted
separately. `unsupported` and `inconclusive` never count as a pass.

## Measured results

Control suite (`powercut suite`, 5 targets × 4 scenarios, 2 attempts per
boundary). Expectations are stated in `fixtures/manifest.json` before measurement;
18/18 campaigns matched on the current tree (20/20 on an earlier extended run).
Rows below are the `orders`/`shrink` pair; `ledger`
(≈30 KB, several `write(2)` calls) and `unicode` behave the same way — except that
`unsafe_json` then fails **4 of 6** boundaries instead of 1, because a snapshot
that large is written in several pieces and can be torn.

| target | scenario | boundaries | failing | verdict |
| --- | --- | --- | --- | --- |
| `unsafe_json` — in-place overwrite | orders / shrink | 3 | 1 | **fail** (expected) |
| `unsafe_json` | ledger / unicode | 6 / 3 | 4 / 1 | **fail** (expected) |
| `atomic_json` — staging + rename | orders / shrink | 5 | 0 | pass (expected) |
| `atomic_json` | ledger / unicode | 8 / 5 | 0 | pass (expected) |
| `sqlite_store` — transaction, DELETE journal, `synchronous=FULL` | orders / shrink | 23 | 0 | pass (expected) |
| `sqlite_store` | ledger / unicode | 63 / 23 | 0 | pass (expected) |
| `tinydb` 4.8.2 — `JSONStorage` (PyPI wheel, sha256 pinned) | orders (growth) | 6 | 0 | pass (measured) |
| `tinydb` 4.8.2 | shrink / unicode | 6 | 2 | **fail** (expected on shrink, measured on unicode) |
| `nexus_orders` — written by the agent during this build | orders / shrink | 5 | 0 | pass (expected) |
| `nexus_orders` | ledger / unicode | 8 / 5 | 0 | pass (expected) |
| `dbm_dumb` — stdlib `shelve` over `dbm.dumb` | orders / shrink | 17 | 9 / 6 | **fail** (expected) |
| `shelve_gdbm` — same API, default gdbm backend | orders / shrink | 0 | — | **unsupported** (shared mmap) |

Instrumentation overhead, measured across 86 recorded campaigns: a traced save
costs **1.4×–4.4×** an untraced one in the Docker sandbox (median 2.1×) and
2.6×–5.9× with `--sandbox local` (median 3.4×); the untraced save itself is
0.02–0.08 s. Every run records its own `timing.overhead_ratio` — read that, not a
single number quoted out of context.

### A real upstream defect, not a fixture

TinyDB 4.8.2 rewrites its JSON file in place: seek to zero, write, flush, fsync,
truncate. When the replacement is **shorter** than the previous snapshot,
interrupting the process right after that write leaves a complete new JSON object
followed by the stale tail of the old one:

```text
{"_default": {"1": {"ORD-101": "paid", "ORD-102": "sent"}}} shipment", "ORD-103": "cancell…
└──────────────── complete new snapshot ───────────────┘└──── stale tail ────┘
```

The store no longer parses, so every previously committed record is gone. The
adapter drives the real upstream `JSONStorage` from the pinned wheel; this
reproduces the documented in-place-rewrite risk (TinyDB issue #467) at the storage
layer, and does not claim TinyDB promises crash atomicity. When the snapshot grows
the same code passes, which is exactly why round-trip tests miss this.

### Real libraries, not just fresh generations

Generated code is only one input. The same check runs against code you did not
write this week, and the result is blunter:

| target | boundaries | losing committed data | failure mode |
| --- | --- | --- | --- |
| `unsafe_json` (minimal in-place write) | 3 | 1 | storage unreadable |
| **`dbm.dumb`** — Python's own stdlib `shelve` backend | 17 | **8–9** | 3 unreadable, 6 **return an empty store, no error** |
| **TinyDB 4.8.2** — pinned PyPI wheel | 6 | **2** | stale tail, store unreadable on the shrink path |
| `shelve` with `gdbm` | — | — | **refused**: gdbm uses a shared mmap, outside the fault model |

Every store above ships in production, passes its own tests, and is used through a
public API that says nothing about crashes. Two of them are in the Python standard
library. In `dbm.dumb` the worst case is not an exception — it is a process that
restarts cleanly and shows an **empty order book**, which is the failure mode that
gets discovered days later in a backup.

That is the result worth leading with. The generation rate below is a secondary
observation about one harness in one week; the stdlib and TinyDB cases are not
model-dependent at all.

### Does AI-generated persistence code lose data?

44 independent generations from one Nexus-routed harness (Claude Code, model alias
`auto`, no tools) across **16 tasks** from a fixed bank of realistic local-store
features, 2 to 6 samples per task, each generation given only its feature request
and a passing round-trip test:

| outcome | count |
| --- | --- |
| usable module returned | 40 |
| reply contained no code (recorded, not hidden) | 4 |
| failed the functional test | 0 |
| **passed the functional test but lost committed data under a crash** | **2 of 40 (5%)** |
| 95% confidence interval (Wilson) | 1.4% – 16.5% |

Both unsafe generations made the same mistake: `open(path, "w")` on the live file.
The other 38 wrote better code than the hypothesis assumed — usually a staging file
plus `os.replace`. Note what the clustering means: the two defects came from **two
distinct tasks** (`queue`, `autosave`), and both of those tasks also produced safe
generations, so this is generation variance rather than a property of the task. The
Wilson interval assumes independent samples and the samples are nested in tasks, so
treat 1.4–16.5% as optimistic.

Incidence alone is the weakest way to state this, because the blast radius is not
small: in an affected module **1 of 3 save boundaries was fatal and every committed
record was lost**. It is one specific window, not every save — the boundary is the
`open(path, "w")` call that truncates the live file, and a crash at the completed
`write` or at `close` on its own is harmless. 5% of modules × total loss in that
window is a different number from 5% of modules.

**I tested a confound and it did not hold.** A small snapshot can hide a defect,
because one completed `write(2)` is atomic under a process-kill model. So the same
40 modules were re-scored under a ~30 KB snapshot (several syscalls per save) and
under a shorter-replacement scenario: `scripts/rescore.py` ran 116 further campaigns
and found **the same two modules and no others**. The verdict is stable across
workload sizes for this sample, which means the 5% is not an artefact of a small test
payload.

The paired experiment is the interesting part, and the result is **negative for
us**: both arms repaired every failure they were shown. With a comparable budget and
a plain "review for reliability" instruction, the same model reached
temp-file-plus-rename without ever seeing a counterexample (baseline repaired 1/1,
Powercut-assisted 2/2). Re-scoring the agent-patched modules independently: 18
modules, **0 unsafe**, 1 inconclusive (it left the fault model). What Powercut added
was not repair capability but *evidence and enforcement*: a failure nobody could
argue with, a machine-checked acceptance criterion, and one Powercut-arm candidate
that was rejected for moving storage outside the verified directory.

Cost, measured from the per-call telemetry: $0.08 per generation, $0.38 per
baseline arm, $0.53 per Powercut arm, 1–3 s per verification campaign. Reproduce the
pooled figures with `python scripts/pool_benchmarks.py`.

**What this study does not show.** That Powercut makes an agent smarter, that 5%
generalises beyond this interface, this harness and this week, or that the repair
arms differ — at these sample sizes they do not.

**What it does show.** Functional tests are blind to a class of defect real users
hit; the failure is deterministic and reproducible; a model can be told exactly what
it missed; and acceptance can be decided by a machine rather than by the author's
confidence.

### Agent repair, with the verifier in charge

```bash
$ powercut repair <failing-run> --iterations 2
iteration 1 · budget $1.20
  agent auto · 3.55s · 6134 in / 1070 out · $0.057
  verifying public scenario + held-out
  INCONCLUSIVE public · INCONCLUSIVE held-out
iteration 2 · budget $1.14
  agent auto · 5.92s · 6045 in / 290 out · $0.042
      PASS     public ·     PASS     held-out
verified · repair accepted after 2 iteration(s) · $0.100 of inference
```

Iteration 1 is shown because it genuinely failed verification: the candidate did
not make its own boundaries deterministic. Nothing about that iteration is staged.
The run is
[`evidence/runs/unsafe_json-orders-repair-2-iterations/`](evidence/runs/unsafe_json-orders-repair-2-iterations/)
(`repair/iteration-1` rejected, `repair/iteration-2` verified).

A later, fresh run of the same command on the same failure needed **one**
iteration and $0.041
([`evidence/runs/unsafe_json-orders/`](evidence/runs/unsafe_json-orders/)). Both are
published because the spread is the honest result: at this budget the loop is
"one or two calls, $0.04–$0.10", not a fixed cost.

The first patch above was authored by the agent, and it is worth reading what
Powercut did and did not contribute: the model knew the temp-file pattern; it did
not know that *this* file was truncated before the write, and it could not check
its own claim afterwards. Powercut supplied the specific failure and refused the
patch that did not fix it.

## Fireworks Nexus integration

The repair agent is Claude Code routed to Fireworks models by the Nexus CLI.
`powercut/agents/nexus.py` runs it headless and records only what the harness
reports: the model alias (`auto`), turns, input/output tokens, `total_cost_usd`,
`duration_api_ms`, wall time, and a redacted event stream. Nexus Auto decides the
backend model; Powercut never guesses why and never fabricates routing.

### Which model actually ran

`auto` is the only alias this account can request (`nexus model list` returns
`count: 1`; asking the CLI for a specific id answers "isn't in this account's model
list"), but the gateway names the backend model on every assistant message, so
routing is *observable* even when it is not *selectable*. Powercut records those ids
per message, and `scripts/routing_report.py` replays every saved event stream to
report them -- no inference, no guessing:

| served model | share of messages | calls | cost (apportioned) |
| --- | --- | --- | --- |
| `deepseek-v4p1-flash-1017-ultrafast` | 64.9% | 49 | $9.19 |
| `glm-5p3` | 29.8% | 27 | $2.43 |
| `deepseek-v4p1-flash-1214-ultrafast` | 5.2% | 7 | $0.33 |

81 recorded calls, 128 turns, $11.95 total, one task served by three different
models. Cost is apportioned by message share and marked as such, because the
harness reports cost per requested alias rather than per served model. Nothing here
explains *why* Auto chose a model.

Which parts of this repository the agent wrote, with the prompts and diffs, is in
[docs/nexus-development.md](docs/nexus-development.md).

In the default `oneshot` mode the agent is invoked with **all tools disabled**, so
it can only return text. That is what makes "the repair agent cannot weaken the
verifier" an enforced property: it cannot read the contracts, edit the oracle, or
touch recorded evidence. Each returned candidate is written to a new run and
re-verified from scratch, including a held-out scenario that was never shown to
it. `--mode tools` exists for richer agent behaviour and is documented as weaker
isolation.

## Supported fault model

Process crash (`SIGKILL` at a successful Linux syscall exit) plus restart. **Not**
power loss: page cache and device caches survive, so a single completed `write(2)`
is atomic under this model and is reported as a pass. Instrumented operations:
`open`/`openat` with `O_TRUNC` or `O_CREAT`, `write`, `pwrite`, `writev`,
`truncate`, `ftruncate`, `rename*`, `unlink*`, `fsync`, `fdatasync`, `close`.
Out-of-model constructs (fork/clone, io_uring, shared writable `mmap`, `sendfile`,
`copy_file_range`, `splice`, `fallocate`, `pwritev`) are reported as
`unsupported`, never as pass. Full detail: [`docs/fault-model.md`](docs/fault-model.md).

## Limitations

One interface shape (whole-snapshot replacement), one process, one writer, local
filesystem only. The tracer is not a sandbox. Inference is nondeterministic, so a
fresh generation differs from the one in an earlier run. Samples are small and
should not be extrapolated to all AI-generated software. Full list:
[`docs/limitations.md`](docs/limitations.md).

## Prior art

Powercut does not claim to be the first system to inject faults into persistence
code, nor the first to combine fault injection with automated repair. It builds on
ideas from ALICE, CrashMonkey, Ferrite, LazyFS, Antithesis and PromptCrash. What it
adds is a small, reproducible loop an agent can actually close: deterministic
application-level crash counterexamples, an independently locked contract, held-out
verification of the patch, and honest accounting of what the fault model cannot see.

## Repository layout

```text
powercut/
  engine/       tracer (ptrace), worker, campaign runner, workspace snapshots
  verification/ contracts + the recovery oracle
  agents/       Nexus invocation, counterexample builder, bounded repair loop
  benchmark/    paired baseline vs Powercut study, task bank
  api/          FastAPI + SSE for the dashboard
  cli.py        scan · verify · suite · reproduce · report · runs · routes · repair · benchmark · serve
examples/       a small app (order desk) whose own tests pass and whose store does not
fixtures/       unsafe/atomic/SQLite/TinyDB controls + manifest with expectations
tests/          oracle, workspace, agents, CLI, tracer, end-to-end engine
frontend/       React + TypeScript dashboard
docs/           fault model, reproduction, benchmark methodology, Nexus, limitations,
                and nexus-development.md -- what the agent wrote, with evidence
.powercut/      run artifacts (reports, traces, patches, benchmark rows)
```

## Licence

MIT.
