# POWERCUT dashboard

React + TypeScript + Vite + Tailwind front end for the Powercut crash-consistency
runner. It is a read-only view over the same artifacts the CLI writes: every
number on screen comes from the FastAPI surface in `powercut/api/app.py`, nothing
is mocked or estimated.

## Requirements

- Node 18+ (developed on Node 22)
- The Powercut API reachable on the same origin

## Install and build

```bash
cd frontend
npm install
npm run build      # type-checks, then writes frontend/dist
```

`npm run build` runs `tsc --noEmit` first, so a TypeScript error fails the build.

## Serve

`powercut serve` mounts `frontend/dist` at `/` when it exists:

```bash
cd ..                                  # repository root
.venv/bin/python -m powercut serve --port 8001
# → http://127.0.0.1:8001/
```

## Develop

```bash
npm run dev        # http://127.0.0.1:5173
```

Vite proxies `/api` to `http://127.0.0.1:8001`, so start the API server first.
Without it the app renders its "cannot reach the Powercut API" banner instead of
data.

## Views

Hash routing, so the built app needs no server-side rewrite:

| Route | View |
| --- | --- |
| `#/overview` | recent runs table, per-target manifest, sandbox health, and the scan control with live SSE progress |
| `#/run?run=<id>` | verdict, fault model, counts, contract checks, timing/overhead, scenario |
| `#/timeline?run=<id>` | ordered persistence operations with source lines; per-boundary expected vs recovered state, lost records, attempts |
| `#/matrix?run=<id>` | one keyboard-navigable cell per tested boundary, legend with counts |
| `#/repair?run=<id>[&it=N]` | repair iterations, diff, counterexample prompt, recorded agent telemetry, independent public + held-out verification |
| `#/compare?run=<id>` | original vs verified repaired source side by side, plus the patch |
| `#/benchmark[?bench=<id>]` | baseline vs Powercut comparison with sample sizes and raw per-task rows |

## Sources of truth

- `/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/file` — `.powercut/runs/<run>/report.json`,
  `repair/summary.json`, `repair/iteration-N/*`, `target/store.py`
- `/api/targets` — `fixtures/manifest.json`
- `/api/benchmarks`, `/api/benchmarks/{id}` — `.powercut/bench-*/results.json`
- `/api/scan` + `/api/events/{job_id}` — starts a campaign and streams its phases,
  traced boundary count, per-boundary results, and the final verdict

The scan control is the only mutating action in the UI; it calls the same
`POST /api/scan` the CLI would. Repair iterations are shown for runs that already
have them — this dashboard never starts an agent run.

## Layout

```
src/
  App.tsx                 route switch + data loading
  lib/api.ts              typed fetch helpers, useApi, EventSource subscribe
  lib/types.ts            report / repair / benchmark shapes
  lib/scan.ts             pure reducer for streamed scan events (+ dedupe key)
  lib/benchmark.ts        normaliser for benchmark results files
  lib/format.ts           number, time, sha and status formatting
  lib/route.ts            hash router
  lib/theme.ts            light/dark preference
  components/             Layout, Status, ui primitives, Code/Diff, ScanPanel
  views/                  Overview, RunDetail, Timeline, Matrix, Repair, Compare, Benchmark
```
