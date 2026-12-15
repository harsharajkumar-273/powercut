# Evidence bundle

Curated, redacted artifacts from real runs on the machine that built Powercut.
Produced by `python scripts/export_evidence.py`; credentials and absolute home
paths are scrubbed and the export fails if either survives a scan.

| path | what it proves |
| --- | --- |
| `runs/unsafe_json-orders/` | a reproducible data loss: `open(..., "w")` truncates before writing, killing there destroys two committed records. Includes the agent's `repair/` with per-iteration prompts, patches, telemetry and independent verification. |
| `runs/atomic_json-orders/` | the same test on a staging-file-plus-rename writer: five boundaries, no loss. |
| `runs/sqlite-orders/` | a transaction-based control: twenty-three boundaries, no loss. |
| `runs/tinydb-shrink/` | a genuine upstream defect in TinyDB 4.8.2 `JSONStorage`: a shorter replacement leaves a complete new JSON object followed by the stale tail, so the store becomes unreadable. |
| `runs/tinydb-orders/` | the same upstream code when the snapshot grows: passes. This is why round-trip tests miss it. |
| `benchmarks/*/results.json` | raw per-task rows for the paired baseline vs Powercut study, including the unusable replies. |
| `index.json` | what was copied, from which run id, and the credential-path scan result. |

Every `report.json` carries the fault model, the discovered operation trace with
source lines, the per-boundary attempts, the expected and recovered state, the
lost records, the sandbox image digest, the instrumentation overhead, and a
`meta.reproduce` command. Reproduce one with:

```bash
python -m powercut reproduce <run-id>          # the run id named in index.json
```
