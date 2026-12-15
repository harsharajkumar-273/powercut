# Demo script (90 seconds)

Target: a cold viewer understands the product by 0:20, believes it by 0:45, and
sees the loop close by 1:20. Everything on screen comes from a real run on this
machine; no number is typed by hand.

## Before recording

```bash
cd ~/code/powercut     # or wherever you cloned it
python -m pytest examples/order_desk -q         # 6 passed
python -m powercut scan --target order_desk     # must print FAIL
python -m powercut scan --target atomic_json    # must print PASS
python -m powercut serve --port 8000            # dashboard at 127.0.0.1:8000
scripts/demo.sh --no-agent                     # rehearse the beats end to end
```

Have these tabs ready: **The story** (default landing view: pass → crash → loss →
repair → verified on one screen), a failing run's **Timeline**, the **Crash matrix**,
the **Repair workspace** with a verified repair, and **Benchmark**. The Story view is
the demo surface; the other views are where a technical judge drills in.

## Beat sheet

| Time | On screen | Narration |
| --- | --- | --- |
| 0:00 | Terminal: `pytest examples/order_desk -q` → `6 passed` | "This application passes every test its developer wrote." |
| 0:04 | `powercut scan --target order_desk` | "Watch what happens when we interrupt a single save." |
| 0:06 | Terminal output: `FAIL fp01-… · 2 records lost` | "Three persistence operations. We crash the process at each one and restart it." |
| 0:14 | **The story** view, top to bottom | "The test passes. Three persistence operations; we kill the process at each one. Line 16 — `open(..., 'w')` truncates the file before anything is written. The two committed orders are gone, and a fresh restart cannot read the store at all." |
| 0:24 | Crash matrix, one red cell, click | "Every cell is a real kill and a real restart. The other two pass, and we say so." |
| 0:32 | `powercut scan --target atomic_json` → PASS | "Write to a staging file, fsync, rename. Five boundaries, no loss. That is what correct looks like under this fault model." |
| 0:40 | CLI: `powercut repair <run>` | "Now the Nexus-connected coding agent gets the counterexample: the trace, the bytes on disk at the crash, the expected recovery." |
| 0:50 | Repair workspace: iteration 1 rejected, iteration 2 verified | "Its first patch is not accepted — our verifier still finds a boundary it cannot certify. The second is verified independently, including a held-out scenario the agent never saw." |
| 1:04 | Before/after view | "Same interface, same tests, and now it survives the crash. Cost: two agent turns, ten cents." |
| 1:12 | Benchmark view | "Paired arms, same model, same turn budget. The only difference is the evidence the agent gets." |
| 1:16 | Terminal: `powercut routes` | "And because Nexus routes for us, here is which Fireworks model actually served every turn: three models, with the share of messages and the cost each carried." (This is the favourite Nexus feature.) |
| 1:22 | TinyDB run | "This is not a toy: the same check reproduces the in-place-rewrite defect in TinyDB 4.8.2, straight from the PyPI wheel." |
| 1:32 | `dbm_dumb` run | "And here is Python's own standard library. Nine of seventeen boundaries lose the whole store — six of them by coming back **empty, with no error at all**." |

## What must be said out loud

- The fault model is a **process crash**, and power loss is **not** simulated.
- The agent cannot weaken the verifier: in the default mode it has **no tools**
  and can only return text; the held-out contract is never shown to it.
- Nexus Auto chose the backend model; we report the alias, the served-model ids the
  gateway returned per message (`powercut routes`), and the measured cost, and we do
  not claim to know why a model was selected.
- Favourite Nexus feature, in one sentence: **`powercut routes`** — Nexus Auto's
  routing is observable per message, so the same evidence bundle shows which Fireworks
  model served each turn, what it cost, and how much of the work each model carried.

## Required in the submission

- [ ] Public repository, working install, `README.md` quick start.
- [ ] Demo video with the beats above.
- [ ] Nexus usage shown honestly (CLI + reported telemetry artifacts).
- [ ] Statement of the favourite Nexus feature (per the official video guide).
- [ ] Built during the competition with a coding agent connected through Nexus.
