# Architecture

How Powercut is assembled: which component owns which decision, how one campaign
flows through them, where its artifacts land on disk, and which boundary does the
isolating.

Companion documents: [fault model](docs/fault-model.md),
[reproduction](docs/reproduction.md), [limitations](docs/limitations.md),
[benchmark methodology](docs/benchmark-methodology.md),
[Nexus integration](docs/nexus-integration.md), [roadmap](ROADMAP.md).

## Component map

```text
                    host                                    engine container
  +--------------------------------------+      +--------------------------------------+
  |  powercut/cli.py        (commands)   |      |  powercut.engine.runner              |
  |  powercut/api/app.py    (FastAPI/SSE) |      |    campaign(job) -> report.json      |
  |  powercut/agents/repair.py (loop)     |      |                                      |
  |  powercut/benchmark/runner.py         |      |    +-- tracer.py   ptrace + SIGKILL  |
  |            |                          |      |    +-- worker.py   1 op/interpreter  |
  |  powercut/verify.py  (Campaign)       |      |    +-- workspace.py snapshots, digest|
  |            |                          |      |                                      |
  |  powercut/sandbox.py (Sandbox)  ------+----->|  python -B -m powercut.engine.runner |
  |            |                          |      |            /run/job.json             |
  |            |                          |      |            |                         |
  |            v                          |      |            v                         |
  |  .powercut/runs/<run_id>/             |<-----+  /run/{report.json, events.jsonl,   |
  |    report.json, engine/, repair/      |      |        seed/, data/, logs/}          |
  |            |                          |      +--------------------------------------+
  |            v                          |        --network none, one /run mount,
  |  frontend/dist  <-  /api/*            |        no docker socket, no host env
  +--------------------------------------+

  powercut.verification.contracts + oracle: imported by the engine and by the host.
  They read state only. They never read the target's source.
```

The same contract and oracle modules are used by the engine container, the repair
loop and the benchmark, so every path produces comparable verdicts. The engine
decides nothing about correctness that the oracle does not state.

## Units

| Unit | File | Responsibility |
| --- | --- | --- |
| CLI | `powercut/cli.py` | `scan`, `verify`, `suite`, `reproduce`, `report`, `runs`, `doctor`, `repair`, `benchmark`, `serve`, `selfcheck` |
| Campaign | `powercut/verify.py` | One campaign = one run directory. Writes the target, builds the job, calls the sandbox, adds `meta`, returns `Campaign` |
| Sandbox | `powercut/sandbox.py` | Picks docker or local Linux, builds/caches the engine image by source fingerprint, runs the engine, streams events to `events.jsonl` |
| Engine | `powercut/engine/runner.py` | The campaign sequence: seed, round-trip, functional, discovery, coverage, acknowledged, one crash per boundary, verdict |
| Tracer | `powercut/engine/tracer.py` | ptrace-based syscall tracing, in-model filtering, kill at the requested event prefix, source-line annotation channel |
| Worker | `powercut/engine/worker.py` | One operation per interpreter: `save(payload)` or `load()`, prints `ack` only after the call returned |
| Workspace | `powercut/engine/workspace.py` | Snapshot, restore, digest and JSON rendering of the disposable data directory |
| Contracts | `powercut/verification/contracts.py` | `SnapshotContract` plus the named scenarios; `old`, `new`, `protected`, `deleted`, digest |
| Oracle | `powercut/verification/oracle.py` | `evaluate()` judges recovered states; `summarize()` aggregates point statuses |
| Artifacts | `powercut/artifacts.py` | Run store under `POWERCUT_HOME` (default `.powercut`): create, write, read, find, index, prune, reproduce command |
| Agent | `powercut/agents/nexus.py` | Runs Claude Code through the Nexus CLI; parses the reported telemetry; redacts secrets |
| Feedback | `powercut/agents/feedback.py` | Builds the counterexample prompt from recorded evidence only |
| Repair | `powercut/agents/repair.py` | Bounded loop: prompt, candidate, independent re-verification, per-iteration artifacts |
| Benchmark | `powercut/benchmark/runner.py` | Paired arms from the same generated module, same turn budget, same verifier |
| API | `powercut/api/app.py` | JSON over recorded artifacts and benchmarks, live campaign and repair jobs with SSE streams, static dashboard from `frontend/dist` |

## One campaign, end to end

1. `verify.run_campaign` creates `.powercut/runs/<stamp>-<name>-<scenario>-<sha6>/`
   and writes the source to `target/store.py` and `engine/target/store.py`.
2. `Sandbox.run` writes `engine/job.json` (`run_id`, `scenario`, `repeats`,
   `timeout`, `name`, `kind`, optional `only`) and starts the engine. In docker
   mode the host path is mounted at `/run`, so `root` and `report_out` are both
   rewritten to `/run/...`; in local mode the host paths are used unchanged.
3. The engine writes the module into `seed/store.py` before snapshotting the seed,
   so the module is **inside** the application directory: a module that writes
   next to `__file__` is still inside the traced scope, and every reset puts the
   same bytes back into `data/`. It then resolves the contract by scenario name.
4. Seed: one fresh process performs `save(contract.old)` **without** the tracer.
   Its output must be exactly `ack`. `snapshot_tree(seed)` is the reset image and
   its digest is recorded in `checks.seed`.
5. Round-trip: the data directory is reset from the seed, then two fresh `load`
   processes must both observe `contract.old`. A seed that cannot round-trip
   fails here instead of contaminating later points.
6. Functional: one untraced `save(contract.new)` subprocess is timed into
   `timing.plain_save_s`; two fresh restarts must both observe `contract.new`.
   A module that fails this is reported as functional failure and no boundary is
   blamed for it.
7. Discovery: the same save runs under the tracer with the annotation channel
   enabled and its duration lands in `timing.traced_save_s`; the ratio is
   `timing.overhead_ratio`. The event sequence becomes `trace[]`, each event
   carrying `index`, `op`, `path`, the measured size or length, and `line`.
8. Coverage self-check: the set of files that actually changed in the data
   directory is compared with the paths named by the trace. A changed file with
   no traced operation is a coverage gap and the campaign cannot be `pass`.
9. Acknowledged check: after an uninterrupted save that returned `ack`, only the
   complete new snapshot is acceptable.
10. Crash loop: for each event index, reset to the seed, re-run the save with
    `stop=prefix[:index]`, and require the tracer to confirm `SIGKILL`. Then read
    back with two fresh `load` processes and evaluate against the contract. The
    attempt is repeated `repeats` times (default 2); disagreeing attempts make
    the point `inconclusive`.
11. Verdict: `summarize()` over the point statuses plus the acknowledged and
    coverage checks. `fail` outranks `unsupported`, which outranks
    `inconclusive`, which outranks `pass`; no tested boundary means
    `inconclusive`. The engine exits 0 only on `pass`.
12. The host re-reads `engine/report.json`, attaches the sandbox description and
    wall time, and `verify` writes the final `report.json` with `meta`.

## Boundary identity and attribution

A boundary is the prefix of the recorded event sequence, not a line number and
not an offset. Its identifier is derived from the source hash, the scenario name
and the event prefix:

```text
fp<NN>-<sha256({source_sha, scenario, prefix})[:10]>      e.g. fp01-08ce1042fa
```

Consequences: editing the module changes the source hash and therefore every
point id; two runs of unchanged source over the same scenario produce the same
ids, which is what `powercut reproduce` compares.

Source attribution comes from the worker's line probe. The worker writes `L
<line>` to an append-only descriptor when a new line of the target module starts,
and the tracer appends `S <event json>` at every syscall stop, with the child
stopped while the parent writes. The interleaved file is therefore an exact
ordering, and `engine/logs/annotate.log` maps each event index to the last line
that executed before it. `_annotation_lines` folds it into `trace[].line`, and a
point inherits `line` from its event.

## Artifact layout

```text
.powercut/                                  POWERCUT_HOME, git-ignored
  runs/<run_id>/
    target/store.py                         exact source that was measured
    report.json                             final report: summary, points, trace, meta, sandbox
    engine/
      job.json                              the job the engine received
      target/store.py                       the copy the engine used
      seed/                                 committed seed state (reset image)
      data/                                 disposable application directory
      logs/annotate.log                     interleaved L/S records
      events.jsonl                          engine stdout, one JSON event per line
      report.json                           engine's own report before host metadata
    repair/                                 present only after `powercut repair`
      iteration-<N>/
        prompt.md                           exactly what the agent received
        store.py                            candidate source
        store.patch                         unified diff against the original
        agent.json                          reported model alias, tokens, cost, timings
        agent-events.jsonl                  redacted raw harness event stream
        verification.json                   public + held-out bounded summaries
      summary.json                          outcome: verified, iterations, spent_usd, candidates
  bench-<stamp>/
    results.json                            rows + summary + methodology + limitations
    results.csv                             one row per task and arm
    <task>/{generate.*, generated.py, baseline/, powercut/}
  development.json                          one-off agent call kept as build evidence
```

Run ids are timestamped and suffixed when a name collides, so a run directory is
never rewritten in place. `artifacts.prune` only removes directories without
recorded failures.

## Isolation boundary

Two different boundaries exist, and they are not equally strong.

**Engine (strong).** The engine runs in a container built from the repository
`Dockerfile`: `python:3.12-slim`, dependencies installed with
`--require-hashes` from `requirements.txt`, only `powercut/` copied in. The
container gets `--network none`, one writable mount (`<run>/engine` at `/run`),
`--pids-limit 192`, `--memory 1g`, `--security-opt no-new-privileges`, and no
process environment from the host — `docker run` is invoked without `env=`, so
nothing from the host shell is inherited. No Docker socket is mounted and no
host path outside the run directory is reachable. The image carries no `USER`
directive, so the engine runs as the image's default user inside the container;
the isolation comes from the container boundary and the mount/network limits,
not from a reduced user or a dropped capability set.

Inside that container, each traced child is additionally constrained: its own
working directory, `RLIMIT_CPU` 3 s, `RLIMIT_FSIZE` 8 MiB, `RLIMIT_AS` 512 MiB,
`RLIMIT_NOFILE` 64, `RLIMIT_CORE` 0, descriptors above the annotation channel
closed, and an environment stripped to `PATH`, `LC_ALL` and
`PYTHONDONTWRITEBYTECODE`.

**Agent (weak by construction, weaker in `tools` mode).** The default `oneshot`
mode invokes `claude -p --output-format stream-json --tools ""`, so the repair
agent has no tools and can only return text; it cannot read the contracts, edit
the oracle, or touch artifacts. `tools` mode grants
`Read,Write,Edit,Bash,Glob,Grep` and runs the harness on the host, where the
host filesystem is reachable in principle. That is why candidates from either
mode are never trusted: they are written to a fresh run and re-verified from
scratch on both the public and the held-out scenario.

The tracer is not a sandbox. It observes one child it forked and kills it; it
does not confine the workload. The confinement in this stack is the container.

## Known duplication

`powercut/` also contains `engine.py`, `tracer.py`, `worker.py`, `nexus.py`,
`contracts.py` and `benchmark.py` from an earlier single-module revision. The
packages `powercut/engine/` and `powercut/benchmark/` shadow the same-named
modules on import, so `powercut.engine` resolves to `powercut/engine/__init__.py`.
Nothing in the live paths — CLI, API, self-check, repair, benchmark — imports any
of the top-level modules; they import only each other. The live contracts live in
`powercut/verification/contracts.py` and the live agent in
`powercut/agents/nexus.py`. The top-level files are dead weight, not part of the
design.
