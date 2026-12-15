# What the Nexus agent wrote, and how to check it

The buildathon rules require a project built during the event with a coding agent
connected through Fireworks Nexus, and require the submission to say **which parts
were developed during the event and which agent was used**. This file is that
record. Every entry links to the artifacts of the session that produced it: the
prompt, the agent's reply, its diff, the verification log it was judged by, and the
telemetry the harness reported.

Agent: **Claude Code 2.1.145**, headless, routed to Fireworks models by **Nexus CLI
0.12.8** against `api.fireworks.ai`, requested model alias **`auto`**. Scaffolding:
`scripts/nexus_dev.py`, which refuses to run on a dirty tree, so the recorded diff is
the agent's and nothing else's.

```bash
# reproduce an entry end to end (spends inference)
.venv/bin/python scripts/nexus_dev.py --task scripts/tasks/prune.md \
    --verify ".venv/bin/python -m pytest tests/test_cli.py -q"
```

## Entries

### 1. `powercut runs --prune N` — feature, 2026-12-15

| | |
| --- | --- |
| Task | `scripts/tasks/prune.md` |
| Evidence | [prune/](prune/) — `prompt.md`, `agent-events.jsonl` (redacted), `changes.diff`, `reply.md`, `verify.log`, `record.json` |
| Files changed | `powercut/artifacts.py`, `powercut/cli.py`, `tests/test_cli.py` |
| Telemetry | alias `auto`, 10 turns, 32.2 s, 50273 in / 3484 out tokens, $0.383 |
| Agent's own verification | `.venv/bin/python -m pytest tests/test_cli.py -q` → exit 0 |
| My verification | 59 tests in the Linux container; a copy of the real run store pruned to N=1 keeps all 64 evidence runs and removes only disposable passing ones |
| Commit | `238c137` |

The agent chose the semantics nobody asked it for and they were kept: a run is
*evidence* if it has reproducible failures or a repair record, and evidence is never
deleted, so pruning cannot silently destroy the artifacts the README cites.

### 2. Tracer/worker/runner audit — review, 2026-12-15

| | |
| --- | --- |
| Task | `scripts/tasks/tracer-audit.md` |
| Evidence | [tracer-audit/](tracer-audit/) |
| Tools granted | `Read,Glob,Grep` (no edits; the harness refuses a dirty tree anyway) |
| Telemetry | alias `auto`, 6 turns, 294 s, 30239 in / 29360 out tokens, $0.901 |
| Outcome | four findings, ranked; I accepted two, refuted one, documented the last |

What came of it, honestly:

- **Accepted — `_terminate` could block forever.** `waitpid(pid, 0)` after SIGKILL
  has no deadline, so a child in uninterruptible sleep would hang a campaign with no
  output. Now polls with a 30 s grace and returns `False`, which surfaces as an
  unconfirmed kill (inconclusive) instead of a hang.
- **Accepted — stale `pending` pair.** The syscall pair is now cleared on a failed
  (`-ERESTARTSYS`) exit so the invariant is local rather than implicit.
- **Refuted — "recovery that mutates storage never gates a verdict" (rated high by
  the agent).** I implemented the veto it proposed and then removed it: it made
  `sqlite_store`, a *correct* control, inconclusive, because SQLite rolls a hot
  journal back inside `load()`. A store that rebuilds a legal snapshot from a sidecar
  also loses nothing. The real defect was silence, so the report now states
  `observation.mutating_boundaries` and says those verdicts describe the post-recovery
  image. `fixtures/self_repairing` and `tests/test_engine_integration.py` pin both
  halves of that decision.
- **Documented — event abstraction is content-blind.** `write` records path and byte
  count, not offset or content, and temp files are aliased positionally, so a
  behaviourally different replay can match the same prefix; post-boundary divergence
  is unobservable by construction. In `docs/limitations.md`.
- **Also changed as a result:** the read-only check now compares only files present in
  the seed state, so a crash artifact the crash itself created (SQLite's journal) is
  not mistaken for a rewritten store.

### 3. Code the agent wrote elsewhere in this repository

Not scaffolding, not fixtures — code that shipped:

| What | How it was produced | Evidence |
| --- | --- | --- |
| 44 candidate persistence implementations | `powercut benchmark --generate-only`, one Nexus call each | `.powercut/bench-*/**/generate.events.jsonl`, `results.json` |
| 3 repair patches to a failing store | `powercut repair`, `oneshot` mode with all tools disabled | `.powercut/runs/*/repair/iteration-*/` (`store.patch`, `store.py`, `verification.json`) |

Those two are the product working, not the product being built, and they are
measured in `PROGRESS.md` rather than claimed here.

## Which Fireworks model served which turn

`auto` is the only alias this account can request (`nexus model list --json` →
`count: 1`). The gateway still names the backend on every message, so routing is
recorded rather than guessed. `powercut routes` replays the saved streams:

```text
$ powercut routes
81 recorded calls, 248 messages, 0 without usable events

served model                          msgs   share  calls  cost usd
deepseek-v4p1-flash-1017-ultrafast     161   64.9%     49    9.193*
glm-5p3                                 74   29.8%     27    2.432*
deepseek-v4p1-flash-1214-ultrafast      13    5.2%      7    0.330*

* cost apportioned by message share: the harness reports cost per requested alias,
  not per served model.
```

The pruning task above was served by all three models inside 32 seconds. Nothing in
this repository claims to know *why* Auto chose one.

## What the agent did not write

The engine (`tracer.py`, `injector`, `executor`), the contracts and oracle, the
sandbox, the tracer fixes, the dashboard and these documents were written by me
during the same event. `git log` is the authority: only `238c137` is agent-authored
end to end, and it says so in its message.

## Redaction

`agent-events.jsonl` files are passed through a redactor that removes `fw_…`/`sk-…`
tokens, `authorization`/`bearer`/`api_key` patterns and absolute home paths. No API
key, account id or dashboard screenshot is stored in this repository.
