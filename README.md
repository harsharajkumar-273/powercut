# Powercut

**Your AI wrote the code. We crash it before your users do.**

Powercut interrupts a Python process at every persistence boundary it can find,
restarts it in a fresh process, and checks an independent contract: did the data
that was already committed survive? It also runs inside the agent's loop: a Claude
Code **Stop hook** runs `powercut verify` and blocks the agent from finishing while
its store still loses data. Powercut is built with **Fireworks Nexus** — the repair
agent is Claude Code routed through the Nexus CLI to Fireworks models, and
`powercut routes` reports which model served each turn.

## Start here: a real bug in TinyDB 4.8.2

TinyDB 4.8.2's `JSONStorage` rewrites its JSON file in place — seek to zero, write,
flush, fsync, truncate. When the replacement is shorter than the previous snapshot,
a crash after the write leaves a complete new JSON object followed by the stale tail
of the old one, so the store no longer parses and every committed record is gone.
The adapter drives the real upstream `JSONStorage` from the pinned PyPI wheel
(`tinydb==4.8.2`, sha256 in `requirements.txt`); it is not a reimplementation.

```text
$ powercut scan --target tinydb --scenario shrink

POWERCUT tinydb · scenario shrink · upstream-adapter
▸ committing the initial state
▸ running the operation uninterrupted
▸ discovering persistence boundaries
  discovered 6 persistence boundaries · 2.0× one save
▸ interrupting every boundary
      PASS     fp01-7f180722e5
      PASS     fp02-4b06581580
      FAIL     fp03-d62f7bc153 · 1 records lost
      FAIL     fp04-d5972c02bf · 1 records lost
      PASS     fp05-f9b9018386
      PASS     fp06-95411ea005

    FAIL      20261218T205343-tinydb-shrink-fb0809
target                tinydb (upstream-adapter) · sha256 fb080947c21f
scenario              shrink · 3 committed records → 2
boundaries            4 pass · 2 fail   (6 tested)
matrix                ··✗✗··  6 boundaries
uninterrupted         round-trips
instrumentation       1.96× one save (0.086s → 0.1686s)

  fp03-d62f7bc153  crashed after write on orders.json (line 23)
  reason  restarted application could not read its own storage
  lost    ORD-101
  after restart [null, null]
  reproduce   powercut reproduce 20261218T205343-tinydb-shrink-fb0809 --point fp03-d62f7bc153
```

The same code passes when the snapshot grows (`--scenario orders`). An ordinary
round-trip test exercises both sizes and never crashes in between. This reproduces
the in-place-rewrite risk documented in TinyDB issue #467 at the storage layer; it
does not claim TinyDB promises crash atomicity.

## A second real bug: TinyFlux 1.3.1, which claims the opposite

TinyFlux is a pure-Python time-series database whose README says it "consistently
writes atomically to file". Its `update()` and `remove()` rewrite the live CSV
through a temporary file and `shutil.copy()` — and a copy is not a rename: the
destination is truncated before the replacement arrives. Powercut drives the real
1.3.1 wheel through its public API (`insert`/`update`/`remove`, one point per
order; sha256 in `requirements.txt`):

```text
$ powercut scan --target tinyflux --scenario shrink

POWERCUT tinyflux · scenario shrink · upstream-adapter
▸ committing the initial state
▸ running the operation uninterrupted
▸ discovering persistence boundaries
  discovered 13 persistence boundaries · 1.8× one save
▸ interrupting every boundary
      PASS     fp01-3bda8e5478
      PASS     fp02-2f5573bc09
      PASS     fp03-efdc0f61a8
      FAIL     fp04-a722665da9 · 1 records lost
      FAIL     fp05-c218e5e227
      FAIL     fp06-495d8dcc76
      FAIL     fp07-1c2feb5151
      FAIL     fp08-8ed47f0ee7
      FAIL     fp09-cd014c38c1 · 1 records lost
      PASS     fp10-1f0cba978d
      PASS     fp11-c0a9412288
      PASS     fp12-0c509068d3
      PASS     fp13-32d979dbba

    FAIL      20261219T194502-tinyflux-shrink-2e1f6f
target                tinyflux (upstream-adapter) · sha256 2e1f6fb7dba9
scenario              shrink · 3 committed records → 2
boundaries            7 pass · 6 fail   (13 tested)
matrix                ···✗✗✗✗✗✗····  13 boundaries
uninterrupted         round-trips
instrumentation       1.8× one save (0.1042s → 0.1874s)

  fp04-a722665da9  crashed after open_trunc on orders.csv (line 47)
  reason  recovered state is neither the committed pre-operation state nor the complete new state
  lost    ORD-101
  after restart [{}, {}]
  reproduce   powercut reproduce 20261219T194502-tinyflux-shrink-2e1f6f --point fp04-a722665da9
```

`fp04` is the whole finding in one line: the copy truncated `orders.csv` before
writing the replacement, so a crash there leaves an **empty store** — every
previously committed point is gone. The other failures land between the two
rewrites and come back as a state that is neither old nor new. When the workload
only appends (`--scenario orders`, what a round-trip test does), all six
boundaries pass. This also earned the engine a fix kept on purpose: upstream's
`shutil.copy` reaches the file through `sendfile(2)`, which the tracer used to
reject as unsupported — `sendfile` is now modelled as the write it is. Full
detail and scope of the claim: [`docs/upstream.md`](docs/upstream.md).

A **scan** traces the target's file syscalls, discovers every persistence boundary,
kills the process at each one, restarts it twice, and checks whether the previous or
the new committed snapshot came back intact. The minimal `unsafe_json` fixture shows
the same defect in three boundaries:

```text
$ powercut scan --target unsafe_json

POWERCUT unsafe_json · scenario orders · fixture
...
      FAIL     fp01-e9079d328f · 2 records lost
...
    FAIL      20261215T060218-unsafe-json-orders-abb12d
...
  fp01-e9079d328f  crashed after open_trunc on orders.json (line 16)
  reason  restarted application could not read its own storage
  lost    ORD-101, ORD-102
```

When a scan fails, `powercut repair` hands the deterministic counterexample to a
coding agent connected through Fireworks Nexus and re-verifies its patch from
scratch — the agent cannot mark its own homework. `--candidates N` asks for N
patches in parallel per iteration and keeps the first that passes both the public
and the held-out scenario ([detail](docs/nexus-integration.md)). The **Claude Code Stop hook**
(`examples/claude-code/settings.json`) runs `powercut verify` when the agent tries
to stop: it blocks with the verdict while the store still loses data, and releases
once the store passes ([setup and behaviour](docs/claude-code-gate.md)).

### The result in one paragraph

On a fixed bank of 16 local-store tasks, 44 Nexus generations produced 40 usable
modules; 2 of 40 (5%, Wilson 95% CI 1.4–16.5%) passed their round-trip test and
still lost committed data under a crash. In the paired repair experiment there was
**no difference in repairs**: the baseline arm repaired 1/1 and the Powercut-assisted
arm repaired 2/2, with the same model and comparable turn budget. Powercut's value is
the deterministic counterexample and the gate, not a better fixer. Details below.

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
git clone https://github.com/harsharajkumar-273/powercut.git && cd powercut
python -m pip install -e ".[dev]"     # Python 3.11+; dev adds pytest, tinydb, fastapi, uvicorn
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
python -m powercut scan --target tinydb --scenario shrink  # real TinyDB 4.8.2 defect
python -m powercut scan --target unsafe_json    # the minimal version of that defect
python -m powercut scan --target atomic_json    # the same test on a correct writer
python -m powercut suite                        # 18/18 controls, checked against expectations
python -m powercut runs                         # list local run ids
python -m powercut reproduce <run-id>           # replay a local campaign (use an id from `runs`)
python -m powercut repair <run-id>              # agent patch + verification (needs `nexus login`)
python -m powercut benchmark --tasks 5 --turns 2  # paired study (spends inference)
python -m powercut serve                        # dashboard on 127.0.0.1:8000
python -m powercut routes                       # which Fireworks model served each call
```

`reproduce` works on runs in the local `.powercut/runs/` store; the curated copies
in `evidence/` are committed snapshots, not a run store. `routes` reads the local
event streams under `.powercut/` plus the committed development streams in
`docs/nexus-development/`, so a fresh clone reports the development calls until you
run `repair` or `benchmark` yourself.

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

Control suite (`powercut suite`, 9 targets × 2 scenarios, 2 attempts per
boundary). Expectations are stated in `fixtures/manifest.json` before measurement;
18/18 campaigns matched on the current tree. Rows below include the `orders`/`shrink`
pair and earlier extended runs; `ledger` (≈30 KB, several `write(2)` calls) and
`unicode` behave the same way — except that `unsafe_json` then fails **4 of 6**
boundaries instead of 1, because a snapshot that large is written in several pieces
and can be torn.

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
| **`dbm.dumb`** — the pure-Python `dbm` backend in the stdlib (what `shelve` falls back to when no other `dbm` module is available) | 17 | **8–9** | 3 unreadable, 6 **return an empty store, no error** |
| **TinyDB 4.8.2** — pinned PyPI wheel | 6 | **2** | stale tail, store unreadable on the shrink path |
| `shelve` with `gdbm` | — | — | **refused**: gdbm uses a shared mmap, outside the fault model |

Apart from the minimal `unsafe_json` fixture, every store above is real shipped
code that passes its own tests and is used through a public API that says nothing
about crashes. `dbm.dumb` ships in the Python standard library as the last-resort
`dbm` backend. In `dbm.dumb` the worst case is not an exception — it is a process that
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

### Gate the agent itself: Claude Code Stop hook

`powercut verify` also runs inside the agent's loop. With the Stop hook in
[`examples/claude-code/settings.json`](examples/claude-code/settings.json), a Claude
Code agent that tries to finish while its store still loses data on a crash is
blocked and handed the verdict (boundary, source line, lost records); it can only
stop once the store passes, or after a small block budget with the user told it is
unverified. Setup and behaviour: [docs/claude-code-gate.md](docs/claude-code-gate.md).

## Fireworks Nexus integration

Nexus is the model route for every agent call in this project. The repair agent is
Claude Code routed to Fireworks models by the Nexus CLI.

Where Nexus is used in the code:

- `powercut/agents/nexus.py` — the only place an agent is invoked. It checks
  `nexus status --json` (signed in, Claude Code installed, inference host exactly
  `api.fireworks.ai`), runs `claude -p --model auto` through that environment, and
  records only what the harness reports: the alias (`auto`), turns, input/output
  tokens, `total_cost_usd`, `duration_api_ms`, wall time, per-message served model
  ids, and a redacted event stream.
- `powercut/agents/repair.py` — `powercut repair` sends the crash counterexample to
  that agent and re-verifies its candidate from scratch, including a held-out
  scenario.
- `powercut/benchmark/runner.py` — generation and both benchmark arms call the same
  `ask()` helper, so model configuration and turn budget are identical across arms.
- `powercut/agents/routing.py` — `powercut routes` replays the saved event streams to
  report which Fireworks model served each message.
- `scripts/nexus_dev.py` — the development harness used for the agent-written changes
  recorded in [docs/nexus-development.md](docs/nexus-development.md).

Nexus Auto decides the backend model; Powercut never guesses why and never fabricates
routing. Per-call evidence (`agent.json` and `agent-events.jsonl`) is committed under
`evidence/runs/*/repair/iteration-*/`.

### Which model actually ran

`auto` is the only alias this account can request (`nexus model list` returns
`count: 1`; asking the CLI for a specific id answers "isn't in this account's model
list"), but the gateway names the backend model on every assistant message, so
routing is *observable* even when it is not *selectable*. Powercut records those ids
per message, and `scripts/routing_report.py` / `powercut routes` replay the saved
event streams to report them -- no inference, no guessing:

| served model | share of messages | calls | cost (apportioned) |
| --- | --- | --- | --- |
| `deepseek-v4p1-flash-1017-ultrafast` | 62.2% | 49 | $9.19 |
| `glm-5p3` | 32.8% | 28 | $3.33 |
| `deepseek-v4p1-flash-1214-ultrafast` | 5.0% | 7 | $0.33 |

82 recorded calls, 259 messages, $12.86 total, one task served by three different
models. Cost is apportioned by message share and marked as such, because the
harness reports cost per requested alias rather than per served model. Nothing here
explains *why* Auto chose a model. This is the `powercut routes` output on the build
machine, which reads the event streams in the git-ignored `.powercut/` store plus the
two committed development streams in `docs/nexus-development/`; a fresh clone reports
only the committed development calls (2 calls, 28 messages) until it runs its own
repair or benchmark.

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
`sendfile`, `truncate`, `ftruncate`, `rename*`, `unlink*`, `fsync`, `fdatasync`,
`close`.
Out-of-model constructs (fork/clone, io_uring, shared writable `mmap`,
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
  stop_gate.py  Claude Code Stop hook: blocks the agent until `powercut verify` passes
examples/       a small app (order desk) whose own tests pass and whose store does not;
                examples/claude-code/settings.json is the Stop hook snippet
fixtures/       unsafe/atomic/SQLite/TinyDB controls + manifest with expectations
tests/          oracle, workspace, agents, CLI, tracer, end-to-end engine, stop hook
frontend/       React + TypeScript dashboard
docs/           fault model, reproduction, benchmark methodology, Nexus, limitations,
                and nexus-development.md -- what the agent wrote, with evidence
.powercut/      run artifacts (reports, traces, patches, benchmark rows)
```

## Licence

MIT.
