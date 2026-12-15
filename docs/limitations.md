# Limitations

What Powercut does not test, does not prove, and cannot support, including the
places where the tooling itself is weaker than its output suggests.

## A widely used backend that this tool cannot judge

`shelve` with the default `gdbm` backend is reported as `unsupported`, not as a
pass, because gdbm maps its database file with `MAP_SHARED`. A process kill cannot
torn a shared mapping the way it tears a `write(2)`, so judging it under this
fault model would be dishonest. The same applies to memory-mapped stores in
general (LMDB, some SQLite configurations, many embedded key-value stores). Page
cache and device-level fault injection needs a different mechanism, which this
project does not implement.

## Scope of the guarantee

- **One interface shape.** The contract is whole-snapshot replacement: `save(dict)`
  followed by `load() -> dict`, with recovery allowed to observe exactly the old
  snapshot or exactly the new one. Append-only logs, page-level databases with
  their own recovery, in-place field updates, and multi-key partial commits are
  not expressible in this contract and are not judged. SQLite passes here because
  one transaction happens to match whole-snapshot semantics, not because
  arbitrary SQLite usage is verified.
- **Single process, single writer.** The traced child is the only writer. The
  tracer refuses `clone`/`fork` rather than reasoning about a concurrent writer,
  and two processes on one file are outside the model entirely.
- **Local filesystem only.** No NFS, no SMB, no FUSE, no object-store mount. The
  data directory is a local directory inside the container.
- **One fault model.** Process crash only. No power loss, no `fsync` failure, no
  torn sectors, no reordering, no bit rot, no full disk, no `EIO`. See
  [fault-model.md](fault-model.md) for what that excludes and why.

## What the fault model cannot see

- **A whole-file single `write` cannot be torn by this fault model.** Page cache
  and device caches survive a `SIGKILL`, so a completed `write(2)` is atomic here.
  Code that loses data only under real power loss passes Powercut, correctly, and
  the report says `pass` — which a reader may over-interpret. This is the single
  most likely misreading of a green campaign.
- **`fsync` is traced but not rewarded.** A missing flush cannot be detected,
  because the crash never discards the cache.
- **Directory durability is not modelled.** A rename into a directory whose
  metadata was never flushed is invisible to this model.
- **Recovery of the application's own startup logic** — migrations, repair passes,
  fallback values — is exercised only insofar as `load()` runs in a fresh process.

## Engine and measurement limits

- **The tracer is not a sandbox.** It observes and kills one child it forked. It
  confines nothing. Confinement comes from the container: `--network none`, one
  writable mount, no Docker socket, no host environment, memory and pid limits.
  Running with `--sandbox local` on a Linux host deliberately gives up the
  container boundary, which is why CI uses it only on a disposable runner.
- **The container is not a security boundary against a hostile target.** It runs
  as the image's default user, with the default capability set, because ptrace
  needs it. A target that is actively malicious is not the threat model for the
  engine; the engine runs code you already intend to run.
- **Instrumentation is not free.** A traced save costs roughly 1.9×–3.0× an
  untraced save (untraced save in the 0.02–0.08 s range on the curated fixtures),
  and the per-run value is recorded in `timing.overhead_ratio`. Individual values
  move with machine load and with `--sandbox local`; do not read a single ratio as
  a benchmark of the tracer.
- **Boundary count is bounded by the trace limit.** A workload that issues more
  than 512 persistence syscalls is `unsupported`, not partially tested. A
  campaign with zero tested boundaries is `inconclusive`, never `pass`.
- **The module under test is placed inside the data directory.** That is what
  keeps a module writing next to `__file__` inside the traced scope, and it also
  means the module's own directory is part of the measured tree.
- **Reproducibility is within a machine and an environment, not across them.**
  Point ids depend on the source hash, the scenario and the event prefix; a
  different kernel or filesystem can produce a different sequence, which is a
  different run rather than a failed replay.

## Agent-side limits

- **The default mode is text-only, which is both the safety property and a
  ceiling.** In `oneshot` mode the agent has no tools, so it cannot inspect the
  repository, run tests, or read its own previous artifacts; it works from the
  counterexample in the prompt. Repairs that need code outside the single module
  are out of reach.
- **`tools` mode is weaker isolation.** It grants
  `Read,Write,Edit,Bash,Glob,Grep` and runs the harness on the host. An agent with
  shell access could in principle inspect the verifier, the contracts, or the
  held-out scenario on the host filesystem. It is offered for disposable
  checkouts, and a candidate produced in that mode is still re-verified from
  scratch — but re-verification does not undo an inspected contract.
- **Held-out withholding is prompt withholding, not a secret.** The held-out
  scenario is in the repository. A determined agent in `tools` mode could read it.
- **Inference is nondeterministic.** The same prompt can produce a different
  module, a different number of iterations, and a different cost. A verified
  repair is evidence about one candidate, not about the agent's general ability.
- **Nexus Auto chooses the backend model.** Only the alias `auto` is requestable
  on this account (`nexus model list --json` reports `count: 1`), so no
  *requested*-model comparison exists. The served model is recorded from the id the
  gateway stamps on each assistant message (`powercut routes`), which is attribution
  and nothing more: Powercut never infers or fabricates *why* a model was selected,
  and cost is apportioned by message share when one call spans several models.
- **A per-model quality comparison is missing, and cannot be added here.** With
  `auto` as the only option, the models that served the benchmark cannot be held
  constant across arms, so repair-quality differences cannot be attributed to a
  model.
- **Cost is the harness's estimate.** `total_cost_usd` is what Claude Code
  reported for that call, not an invoice.

## Benchmark limits

- **Small samples.** A handful of tasks and two arms do not support a general
  claim about AI-generated software. Rates are reported with their denominators
  and the raw rows are kept, including failures.
- **One harness, one point in time.** Every arm is routed through Nexus Auto with
  the same harness and turn budget; results describe that configuration on the day
  it ran, not a comparison of models.
- **The arms differ only in evidence, and that is also the confound.** The
  Powercut arm receives a longer, more specific prompt; length alone is known to
  change model output. The design isolates the evidence as the intended
  difference, not as the only possible cause of the difference.
- **The task bank is correlated.** Twelve descriptions of one snapshot API are not
  twelve independent programs.
- **Both arms pay for verification.** The baseline is scored by the same
  instrumented verifier, so wall-clock differences between arms do not estimate
  the cost of adopting Powercut.

## Operational limits

- **The engine needs Linux.** macOS runs it in Docker; without Docker and without
  Linux there is no campaign, and the CLI says so instead of degrading silently.
- **Artifacts grow.** Every campaign keeps its seed, data directory and full
  report. `artifacts.prune` removes old runs without recorded failures only.
- **Recovery that rewrites storage is reported, not vetoed.** A store may repair
  itself inside `load()`; SQLite does exactly that when it rolls a hot journal
  back. Its repaired state is a legal one, so the verdict stands, but the report
  states how many boundaries behaved that way (`observation.mutating_boundaries`)
  because those verdicts describe the post-recovery image, not the raw crash image.
  A store whose repair *fabricates* state that happens to equal a legal snapshot
  would therefore pass. `fixtures/self_repairing` is the control for this.
- **The trace is content-blind.** A recorded `write` describes its path and byte
  count, not its offset (except `pwrite`) or its content, and staging files are
  aliased positionally (`<tmp:N>`). A replay that overwrote where discovery appended
  the same number of bytes matches the same stop prefix, and behaviour *after* the
  kill point is unobservable by construction, since the replay dies there.
- **The dashboard is read-mostly.** It serves recorded artifacts and can start a
  campaign or a repair, but there is no queue, no authentication and no
  multi-user isolation; `powercut serve` binds to `127.0.0.1` by default.
- **An earlier revision once left duplicate modules behind.** The top-level
  `engine.py`, `tracer.py`, `worker.py`, `nexus.py`, `contracts.py` and
  `benchmark.py` were superseded by packages and were removed; nothing imported
  them. Any older checkout still carries them.

## Prior art

The pieces are established: fault injection with record/replay (ALICE),
filesystem crash testing (CrashMonkey, Ferrite, LazyFS), systematic exploration of
concurrency and persistence bugs (Antithesis), and agents repairing code from
counterexamples (PromptCrash). Powercut does not claim to be the first system to
combine fault injection with automated repair. What it claims narrowly is the
combination described in this repository: deterministic process-crash boundaries
derived from a syscall trace, an independent oracle, a held-out check for every
accepted patch, and an agent whose inability to weaken the verifier is enforced by
giving it no tools.
