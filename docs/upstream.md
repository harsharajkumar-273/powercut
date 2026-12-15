# Historical reliability cases

## TinyDB JSONStorage

[TinyDB #467](https://github.com/msiemens/tinydb/issues/467) discusses the risk of interrupting an in-place database rewrite. The experiment targets the actual [4.8.2 wheel](https://pypi.org/project/tinydb/4.8.2/#files) pinned by SHA-256 in `requirements.txt`. The adapter uses the upstream storage API directly, with the order map as document 1 in the default table. This tests the storage layer in isolation. It does not exercise TinyDB query caching or middleware.

The [writer](https://github.com/msiemens/tinydb/blob/v4.8.2/tinydb/storages.py) seeks to offset zero, writes the serialized snapshot, flushes, calls fsync, then truncates to the new length. A shorter replacement exposes an interval where the old suffix can follow a complete new JSON object. A growing snapshot can miss this interval entirely. An ordinary round-trip test exercises both sizes without interruption.

Powercut requires the entire old or new order map to load on restart. This is an application requirement imposed by the experiment. Issue #467 documents a risk, without establishing that TinyDB guarantees crash atomicity. A parse error means records are unavailable through the reader. Fragments may still exist in the captured bytes. No comparison against a human fix is claimed.

## Other reports

These are research leads only. None counts toward executed reproductions.

- [Tor sbws changelog](https://tpo.pages.torproject.net/network-health/sbws/CHANGELOG.html) associates #40077 with atomic JSON lines output in `resultdump.py`. It lists the separate `state.dat` change under #40153. The [original ticket](https://gitlab.torproject.org/tpo/network-health/sbws/-/issues/40077) was inaccessible during review. Validate append semantics and revisions before defining a workload.
- [Lirp #325](https://github.com/octaviospain/lirp/issues/325) describes a truncating save in Kotlin. The issue links to merged [PR #350](https://github.com/octaviospain/lirp/pull/350). This needs a JVM workload. The synthetic Python control is independent of Lirp.
- [OpenWorker #204](https://github.com/andrewyng/openworker/issues/204) reports Python stores that overwrite files in place and fail during service initialization if JSON is truncated. A future test should check both availability and preservation of existing records. A service can start successfully by resetting its data and still violate the latter condition.
