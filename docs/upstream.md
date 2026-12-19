# Historical reliability cases

## TinyFlux CSVStorage

[TinyFlux](https://github.com/citrusvanilla/tinyflux) is a pure-Python time-series
database, "the time series version of TinyDB". Its README claims it "consistently
writes atomically to file". The experiment targets the actual
[1.3.1 wheel](https://pypi.org/project/tinyflux/1.3.1/#files) (released 2026-11-17),
pinned by SHA-256 in `requirements.txt`, driven through its public database API:
one point per order, `insert()` for new records, `update()` for changed ones,
`remove()` for deleted ones.

That claim does not survive a process crash. `update()` and `remove()` rewrite the
whole CSV: points are written to a `NamedTemporaryFile`, then
`_swap_temp_with_primary()` calls `shutil.copy(temp.name, self._path)`. A copy is
not a rename — `shutil.copyfile` opens the destination with `'wb'`, so the live
file is truncated first and the replacement is copied in with `sendfile(2)`. A
crash after that `open(O_TRUNC)` leaves an **empty store**: every previously
committed point is gone. `CSVStorage._write()` also truncates the primary in place
(`handle.seek(0); handle.truncate()`).

On the `shrink` scenario (one record updated, one deleted) Powercut found 13
boundaries and 6 lose committed data: two `open_trunc` boundaries come back as an
empty store, and the four boundaries after the first rewrite come back as a state
that is neither old nor new (the updated record alongside the record the save had
deleted). On `orders` (one insert, the append path) all 6 boundaries pass — an
ordinary round-trip test exercises exactly that path and never crashes in between.

Finding this needed one engine change, kept as a fix to Powercut itself: upstream's
`shutil.copy` reaches the file through `sendfile(2)`, which the tracer previously
rejected as outside the fault model. `sendfile` writes into the file behind
`out_fd` at that descriptor's current position, so it is now reported as a write
boundary with the byte count returned. Before that change the campaign was
`unsupported`, not `pass` — the gap was visible, not silent.

Scope of the claim: this is a **storage-layer reproduction under Powercut's
contract**, which requires a restart to observe either the whole old or the whole
new order map. It does not claim TinyFlux promises crash atomicity (beyond the
README sentence quoted above), that every TinyFlux workload is unsafe, or that a
maintainer has acknowledged the finding. No issue has been filed upstream at the
time of writing.

## TinyDB JSONStorage

[TinyDB #467](https://github.com/msiemens/tinydb/issues/467) discusses the risk of interrupting an in-place database rewrite. The experiment targets the actual [4.8.2 wheel](https://pypi.org/project/tinydb/4.8.2/#files) pinned by SHA-256 in `requirements.txt`. The adapter uses the upstream storage API directly, with the order map as document 1 in the default table. This tests the storage layer in isolation. It does not exercise TinyDB query caching or middleware.

The [writer](https://github.com/msiemens/tinydb/blob/v4.8.2/tinydb/storages.py) seeks to offset zero, writes the serialized snapshot, flushes, calls fsync, then truncates to the new length. A shorter replacement exposes an interval where the old suffix can follow a complete new JSON object. A growing snapshot can miss this interval entirely. An ordinary round-trip test exercises both sizes without interruption.

Powercut requires the entire old or new order map to load on restart. This is an application requirement imposed by the experiment. Issue #467 documents a risk, without establishing that TinyDB guarantees crash atomicity. A parse error means records are unavailable through the reader. Fragments may still exist in the captured bytes. No comparison against a human fix is claimed.

## Other reports

These are research leads only. None counts toward executed reproductions.

- [Tor sbws changelog](https://tpo.pages.torproject.net/network-health/sbws/CHANGELOG.html) associates #40077 with atomic JSON lines output in `resultdump.py`. It lists the separate `state.dat` change under #40153. The [original ticket](https://gitlab.torproject.org/tpo/network-health/sbws/-/issues/40077) was inaccessible during review. Validate append semantics and revisions before defining a workload.
- [Lirp #325](https://github.com/octaviospain/lirp/issues/325) describes a truncating save in Kotlin. The issue links to merged [PR #350](https://github.com/octaviospain/lirp/pull/350). This needs a JVM workload. The synthetic Python control is independent of Lirp.
- [OpenWorker #204](https://github.com/andrewyng/openworker/issues/204) reports Python stores that overwrite files in place and fail during service initialization if JSON is truncated. A future test should check both availability and preservation of existing records. A service can start successfully by resetting its data and still violate the latter condition.
