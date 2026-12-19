# Fault model

The exact failure Powercut injects, the syscalls that are in the model, what is
excluded and why, and what a single failing boundary therefore asserts.

## Definition

The injected fault is a **process crash**: the application process is `SIGKILL`ed
at a successful Linux syscall exit and then restarted in a fresh process. The
kernel, the page cache, the device caches and every other process survive. The
kernel does not reboot, no data is lost from memory, and no file operation is
reordered.

```text
  seed state ---> save() runs ---> [stop at syscall exit N] ---> SIGKILL ---> new process ---> load()
                                         ^                                        |
                                         |                                        +-- must observe
                                    exactly one                                  exactly old or
                                    event prefix                                 exactly new
```

The engine reports this in every artifact:

```json
"fault_model": {
  "name": "process-crash",
  "signal": "SIGKILL",
  "boundary": "successful Linux syscall exit",
  "scope": "target data directory only",
  "power_loss": false,
  "note": "Page cache and device caches survive. This is not a power-failure model."
}
```

## What follows from it

- **A single completed `write(2)` is atomic under this model.** The data reaches
  the page cache and stays there; killing the process cannot undo it. So a
  whole-file replacement that issues one `write` and is then killed is expected
  to lose nothing, and Powercut reports that as a pass rather than inventing a
  failure. The `unsafe_json` control shows both sides of this: killing after the
  truncating `open` destroys the committed snapshot, killing after the completed
  `write` does not.
- **`fsync` cannot be observed to matter.** It is traced and it produces a
  boundary, but a crash after it and a crash before it are indistinguishable to
  the next process in this model. Correct code still calls it; the fault model
  cannot reward it.
- **Durability of an acknowledged save is testable.** If `save()` returned
  normally and the process is killed afterwards, the new snapshot must be what a
  restart observes. That is the acknowledged check.
- **Torn writes are still reachable, but only across calls.** A large snapshot
  serialized by CPython is split into several `write` calls; killing between them
  leaves a complete prefix on disk. A shorter replacement written in place over a
  longer file leaves the stale tail. Both are real failures under this model,
  which is why the `ledger` and `shrink` scenarios exist.

## Operations in the model

Recorded only when the syscall succeeded and the path resolves inside the
application directory:

| Operation | Syscalls | Recorded detail |
| --- | --- | --- |
| truncating / creating open | `open`, `openat` with `O_TRUNC` or `O_CREAT` | `op` is `open_trunc` or `open_create`, path resolved from the returned fd |
| write | `write`, `pwrite`, `writev` | `bytes` written; `pwrite` also records `offset` |
| size change | `truncate`, `ftruncate` | `length` |
| rename | `rename`, `renameat`, `renameat2` | `src` and destination `path`, `flags` for `renameat2` |
| delete | `unlink`, `unlinkat` | `path` |
| flush | `fsync`, `fdatasync` | path |
| close | `close` on a descriptor that is not `O_RDONLY` | path |

`close` matters because buffered Python writes reach the kernel at close time, so
a close is a persistence boundary in practice. Read-only descriptors are ignored,
which is why a `load()` produces no failure points.

Temporary files created with `O_CREAT|O_EXCL` and a CPython `tempfile`-style name
are aliased as `<tmp:N>` for the duration of the trace, so a rename from a random
staging name still compares equal across replays. The alias is a naming
heuristic; it never aliases a path that existed when the trace started, and the
alias is resolved back to a real path in `paths`.

## Operations outside the model

These raise `Unsupported` in the tracer. The run is reported `unsupported`, never
`pass`:

- `clone`, `fork`, `vfork`, `clone3` — concurrent writers and child processes
- `io_uring_setup` — asynchronous I/O the tracer cannot order
- `mmap` of a shared writable mapping of a file inside the application directory
- `copy_file_range`, `splice`, `fallocate`, `pwritev`, `pwritev2`

`sendfile` is modelled: it writes into the file behind `out_fd` at that
descriptor's current position, so it is reported as a `sendfile` boundary on
`out_fd` with the byte count the call returned. The source descriptor may live
outside the traced directory; upstream `shutil.copy` stages a temp file there.

Also `unsupported`: an unknown audit architecture, a pathname longer than 4096
bytes, a kernel that does not report the syscall phase, a workload that is not on
Linux with procfs and ptrace, and a trace that exceeds the event limit (512
events).

A campaign is also `unsupported` when the data directory cannot be snapshot
within budget (more than 256 files or 4 MiB), contains a symlink or a special
file, or when the operation issues no traced persistence syscall at all.

## Explicitly not simulated

- **Power loss.** No device flush is dropped, no cache is discarded, no sector is
  torn. A single `write` is never lost in the middle.
- **`fsync` failure.** Disks that report a lie, or fail the flush, are not
  modelled.
- **Reordering.** Write barriers, `O_DIRECT`, and filesystem journal replay are
  not exercised; the directory state between two stops is exactly what the
  syscalls left.
- **Bit rot, media errors, full disks, EIO.**
- **Multiple processes or threads.** Only the traced child is killed. Two writers
  on the same file are outside the model, and the tracer refuses `clone` rather
  than guessing what a concurrent writer would have done.
- **Network and distributed filesystems.** The data directory is a local
  directory inside the container.
- **Recovery of the application's own logic.** The model kills the process; it
  does not corrupt the binary, the interpreter, or the installed dependencies.

## What one boundary asserts

At boundary `fp<N>-<hash>` the following holds and is recorded in
`points[]`:

1. The data directory was reset to the seed snapshot and verified byte-identical
   before the replay (`WorkspaceError` otherwise).
2. The replay reproduced the recorded event prefix exactly. A mismatch is
   `diverged`, which makes the attempt `inconclusive`.
3. The tracer confirmed that the child died from `SIGKILL` and was not merely
   exited.
4. Two independent fresh processes ran `load()` and both returned a dict. No
   output, no parseable output, or a non-dict is treated as data loss, not as an
   error to be excused.
5. Both observations are identical and each is either the complete old snapshot
   or the complete new one. Any other state is a failure, with the missing or
   corrupted records named.
6. Every boundary is attempted `repeats` times (default 2). If the attempts
   disagree on their status or on the observed state, the point is
   `inconclusive`, not `pass`.
7. Recovery is measured, and the measurement is reported rather than silently
   trusted: if a restart rewrote a file that held committed data, the report counts
   it in `observation.mutating_boundaries`. A store may legitimately do that — SQLite
   rolls its hot journal back inside `load()` — so the verdict stands, but those
   verdicts describe the post-recovery image. The read-only comparison covers the
   files that existed in the seed state, so a crash artifact the crash itself created
   is not mistaken for a rewritten store.

## Verdicts

| Verdict | Meaning |
| --- | --- |
| `pass` | Every tested boundary met the contract, and at least one boundary was tested |
| `fail` | At least one boundary lost or corrupted committed data, could not be read back, or two restarts disagreed |
| `unsupported` | The workload left the model, or the engine could not run it |
| `inconclusive` | The evidence is not decisive: replay divergence, unreached boundary, coverage gap, or disagreeing repeats |

Counts are reported separately in `summary.counts`. `unsupported` and
`inconclusive` never count as `pass`, and a campaign with zero tested boundaries
is `inconclusive`. The precedence is `fail` > `unsupported` > `inconclusive` >
`pass`, and the CLI exit code is 0 only for `pass`, 1 for `fail`, 2 otherwise.

The coverage self-check is part of the verdict: if a file changed in the data
directory without a traced operation, the campaign cannot be `pass`, because an
untraced boundary is an untested one and the point count would otherwise
overstate what was proven.
