# Gating a coding agent: the Claude Code Stop hook

Powercut can sit in an agent's own loop, not only after it. Claude Code runs a
**Stop hook** when the agent is about to end its turn; if the hook answers
`{"decision": "block", "reason": ...}`, the agent keeps working with the reason as
its next instruction. `python -m powercut.stop_gate` is that hook: the agent is not
allowed to finish until the store it wrote passes `powercut verify`.

## Set it up

Copy [`examples/claude-code/settings.json`](../examples/claude-code/settings.json)
to `.claude/settings.json` in the project the agent is working on, and point
`POWERCUT_TARGET` at the store module (or its directory). Powercut must be
installed in that environment (`pip install -e path/to/powercut`).

The `timeout` of 600 seconds matters: Claude Code's default hook timeout is 60
seconds, and a full campaign can take longer than that.

The hook verifies the `orders` scenario by default. A store whose defect only
appears on a rewrite path needs `--scenario shrink` in the hook command — upstream
TinyFlux 1.3.1 is exactly that case: it passes `orders` (the append path) and is
blocked on `shrink` (the `update()`/`remove()` rewrite).

## On a fresh folder outside this repository

`scripts/foreign_demo.sh` runs the whole thing in a new temporary folder: an
ordinary JSON order store (nothing from this project), `.claude/settings.json`
with the Stop hook above, and then the two Stop events Claude Code would send.
It takes one settings file to wire up:

```bash
scripts/foreign_demo.sh
# == the agent tries to finish ==
# {"decision": "block", "reason": "... FAIL ... fp01-0398456e0e crashed after
#   open_trunc on orders.json (line 15) ... lost ORD-101, ORD-102 ..."}
# == the agent fixes the store and tries to finish again ==
# {"systemMessage": "Powercut: orders.py verified, committed data survives a crash ..."}
# == a third stop: unchanged and already verified, served from the hash cache ==
# (no output above = released)
```

The hook blocks with the boundary, source line and lost records; after the store
is rewritten to stage a temporary file, fsync it, rename it over the old one and
fsync the directory, the same hook releases it. Nothing about the folder is
special to Powercut.

## What it does on each stop

| `powercut verify` result | hook answer | agent |
| --- | --- | --- |
| pass (exit 0) | `systemMessage`: verified | stops |
| fail (exit 1) | `decision: block` + the verdict: boundary, source line, lost records | keeps working |
| no verdict (exit 2: unsupported construct, sandbox error, timeout) | `systemMessage`: unverified | stops, and the user is told |

Two guards keep it finite and cheap:

- **Content hash.** A store that already passed and has not changed is not
  re-verified, so a clean store costs one campaign per session, not one per turn.
- **Block budget.** After `POWERCUT_GATE_MAX_BLOCKS` blocks (default 3) the agent
  may stop, and the user sees that the store is still not crash-safe. A gate that
  can trap an agent forever is a gate people switch off.

State lives in `.powercut/gate/<session>.json`, already covered by `.gitignore`.

## What it does not do

It does not stop the agent from editing the contract, the oracle or the tests in
the same project; the held-out isolation of `powercut repair` (oneshot mode, no
tools) is still the stronger guarantee. ROADMAP item 5 tracks a PreToolUse guard
for that.

## Checked

`tests/test_stop_gate.py` covers block, pass, cache invalidation on edit, no
verdict, and the block budget. Run end to end on 2026-12-18 with `--sandbox docker`
on macOS: on `fixtures/unsafe_json/store.py` the hook blocked with "crashed after
open_trunc on orders.json (line 16) ... lost ORD-101, ORD-102"; on
`fixtures/atomic_json/store.py` it released with "verified", and the second stop was
served from the hash cache.

Run again on 2026-12-19 in a fresh folder outside the repository
(`scripts/foreign_demo.sh`, `--sandbox docker`): the hook blocked the in-place JSON
store with "crashed after open_trunc on orders.json (line 15) ... lost ORD-101,
ORD-102", released the fixed store with "verified", and stayed silent on the third
stop. With `--scenario shrink` the same hook blocked `fixtures/tinyflux/store.py`
(upstream TinyFlux 1.3.1).
