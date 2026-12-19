# Reproducing results

How to rebuild the environment, re-run the control suite and the upstream TinyDB
case, replay a recorded campaign boundary by boundary, and what a reproduction
does and does not establish.

## Requirements

| Requirement | Why it is needed | Check |
| --- | --- | --- |
| Python 3.11 or newer | the package requires `>=3.11` | `python -m powercut doctor` |
| Linux with procfs and ptrace, or Docker with a Linux daemon | the tracer needs Linux 5.3+ (`PTRACE_GET_SYSCALL_INFO`) | `python -m powercut doctor` |
| `tinydb==4.8.2` | the upstream fixture imports `JSONStorage` | `python -c "import tinydb; print(tinydb.__version__)"` |
| `tinyflux==1.3.1` | the upstream fixture imports `TinyFlux` | `python -c "import tinyflux; print(tinyflux.__version__)"` |
| ~2 GiB free disk | engine image and run artifacts | `python -m powercut doctor` |

The tracing path is Linux-only; on macOS every campaign goes through the engine
image, which is built once and cached under the tag
`powercut-engine:<fingerprint>`, where the fingerprint covers `powercut/**/*.py`,
`Dockerfile` and `requirements.txt`. `--rebuild` forces a rebuild.

```bash
python -m pip install -e '.[dev]'          # pytest, fastapi, uvicorn, tinydb
python -m powercut doctor                  # python, docker, local ptrace, nexus, disk
```

`doctor` gates only on `python`, `fixtures`, and one usable sandbox. Nexus is
reported as a warning: the verification path does not need it.

## Control suite

Twenty campaigns: ten targets under two scenarios, `repeats=2`.

```bash
python -m powercut suite                   # all ten targets, orders + shrink
python -m powercut suite --sandbox local   # same, without the container
```

Every campaign is compared with the expectation recorded in
[`fixtures/manifest.json`](../fixtures/manifest.json). The exit code is 0 only if
every stated expectation held; `any` means the outcome is measured, not asserted.

Independent expectations, and what each one is checking:

| Target | Scenario | Expected | What it demonstrates |
| --- | --- | --- | --- |
| `unsafe_json` | `orders`, `shrink` | fail | truncating `open` before writing destroys the committed snapshot |
| `atomic_json` | `orders`, `shrink` | pass | staging file plus `os.replace`; five boundaries, none lossy |
| `sqlite_store` | `orders`, `shrink` | pass | transaction plus rollback journal; 23 boundaries, none lossy |
| `tinydb` (4.8.2) | `shrink` | fail | in-place rewrite leaves a complete new object followed by the stale tail |
| `tinydb` (4.8.2) | `orders` | measured | growth may not expose the defect; the result is recorded, not asserted |
| `tinyflux` (1.3.1) | `shrink` | fail | update/remove rewrite the live CSV through a temp file and `shutil.copy`, which truncates it first |
| `tinyflux` (1.3.1) | `orders` | measured | the growth path is an append; the result is recorded, not asserted |
| `nexus_orders` | `orders`, `shrink` | pass | agent-written store; verdict measured |

Single targets, if you want one campaign at a time:

```bash
python -m powercut scan --target unsafe_json            # discover and crash every boundary
python -m powercut verify --target atomic_json           # exit 1 unless every boundary passes
python -m powercut scan --target unsafe_json --scenario ledger --scenario unicode
```

`scan` prints a verdict block and the trace timeline; `verify` prints the same and
returns a machine-usable exit code; `suite` is the one to run in CI.

The engine's own self-check runs the full campaign path and asserts the negative
control is caught and the positive control is cleared:

```bash
python -m powercut selfcheck
```

## The upstream TinyDB case

[`fixtures/tinydb/store.py`](../fixtures/tinydb/store.py) drives the real
`tinydb.storages.JSONStorage` from the PyPI wheel, pinned by sha256 in
[`requirements.txt`](../requirements.txt):

```text
tinydb==4.8.2 --hash=sha256:f97030ee5cbc91eeadd1d7af07ab0e48ceb04aa63d4a983adbaca4cba16e86c3
```

The adapter wraps the order map as document `1` of the default table and calls the
storage API directly, so the measured code is upstream's writer:
`seek(0)`, `write`, `flush`, `fsync`, `truncate`. On the `shrink` scenario the
replacement is shorter than the previous snapshot, and the boundary after the
in-place `write` leaves a complete new JSON object followed by the stale tail of
the old one. `load()` then fails to parse, so the previous snapshot is gone as
well. Killing after `ftruncate` is clean, which is why the failure count is
partial rather than total.

```bash
python -m pip install --require-hashes -r requirements.txt
python -m powercut scan --target tinydb --scenario shrink
python -m powercut report <run_id>        # failures, lost records, trace with lines
```

Scope of the claim: this is a **storage-layer reproduction** of the documented
in-place-rewrite risk ([TinyDB issue #467](https://github.com/msiemens/tinydb/issues/467)).
It is not a claim that TinyDB guarantees crash atomicity, that TinyDB is
generally unsafe, or that a maintainer-endorsed fix exists. Powercut's contract
requires the whole old or whole new order map to load on restart; that
requirement is imposed by this experiment, and it is stated as such. See
[upstream.md](upstream.md) for the issue-level background and the research leads
that were not executed.

## The upstream TinyFlux case

[`fixtures/tinyflux/store.py`](../fixtures/tinyflux/store.py) drives the real
`TinyFlux` database API from the 1.3.1 wheel, pinned by sha256 in
[`requirements.txt`](../requirements.txt):

```text
tinyflux==1.3.1 --hash=sha256:395d7729b2fd64bf9a3fb6834f395774216de27393ad40096f11805767d50878
```

Each order is one point in the `orders` measurement (id as tag, status as field).
`save()` applies the smallest diff it can: `insert()` for new records, `update()`
for changed ones, `remove()` for deleted ones. On `shrink` the replacement needs
both `update()` and `remove()`, which rewrite the live CSV through a temporary
file and `shutil.copy()` — the copy opens the destination with `'wb'` and truncates
it before writing with `sendfile(2)`. A crash after that truncation leaves an
empty store; a crash after the first rewrite leaves a state that is neither the
old nor the new snapshot. `orders` only inserts and takes the append path.

```bash
python -m pip install --require-hashes -r requirements.txt
python -m powercut scan --target tinyflux --scenario shrink
python -m powercut scan --target tinyflux --scenario orders
```

Scope of the claim: a **storage-layer reproduction under Powercut's whole-snapshot
contract**. TinyFlux's README says it "consistently writes atomically to file";
this shows the rewrite paths do not do so under a process crash. It is not a claim
that TinyFlux promises crash atomicity beyond that sentence, and no upstream issue
has been filed. See [upstream.md](upstream.md) for the details.

## Replaying a recorded run

Every report records the command that produced it and a reproduction command in
`meta.reproduce`, e.g. `powercut reproduce <run_id>`. Replay rebuilds the campaign
from the recorded source, recomputes every boundary id, and compares statuses:

```bash
python -m powercut reproduce <run_id>
python -m powercut reproduce <run_id> --point fp01-e9079d328f
python -m powercut reproduce <run_id> --repeats 2 --sandbox local
```

Output is one line per boundary (`reproduced` or `DIFFERENT`) plus a final
deterministic/not reproducible verdict, and the exit code is 0 only when every
boundary matched. Because the point id includes the sha256 of the source, a
mismatch after an edit is expected rather than alarming; the comparison is only
meaningful against unedited source.

## What the artifacts preserve

Each run keeps the exact source (`target/store.py`), the engine's copy, the seed
state, the disposable data directory after the last attempt, the interleaved
`L`/`S` annotation log, the engine's stdout as `events.jsonl`, and the engine's
own report alongside the host-enriched one. Nothing in a run directory is
rewritten in place; a name collision produces a suffixed directory.

Artifacts are git-ignored. `POWERCUT_HOME` relocates the store, which is how the
test suite keeps generated runs out of the repository.

## What a reproduction establishes, and what it does not

Establishes: on this machine, with this interpreter and this filesystem, the
recorded syscall sequence recurs, the same boundaries are found, and the same
boundaries lose the same committed records. The kernel, Python and filesystem
versions are recorded in `report.json` under `environment`, and the sandbox mode,
image tag and image digest under `sandbox`.

Does not establish: behaviour under power loss, on another filesystem, with a
second writer, or with an application shape other than whole-snapshot
replacement. Those are outside the [fault model](fault-model.md). Cross-machine
differences in syscall sequences are possible and would show up as changed point
ids, which is a different run rather than a failed reproduction.
