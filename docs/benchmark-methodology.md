# Benchmark methodology

The paired study that compares a review-only agent budget with a Powercut-fed
agent budget: what the arms receive, how candidates are scored, which metrics are
defined how, and where the numbers live.

This page describes the method and deliberately does not print results. Every
figure is reproducible from the artifacts a run writes, and those figures change
when the run is repeated. Read them from `.powercut/bench-<stamp>/results.json`
and `results.csv`.

## Question

Given the same generated starting module, the same agent, the same turn budget and
the same final verifier: does an agent that receives deterministic crash
counterexamples end up with a module that survives a process crash more often than
an agent that receives only functional-test feedback?

Two secondary questions are recorded rather than argued: how often a freshly
generated module that passes a functional test already loses data under the fault
model, and whether either arm introduces regressions.

## Population

[`powercut/benchmark/tasks.json`](../powercut/benchmark/tasks.json) holds twelve
task descriptions for one persistence shape (whole-snapshot replacement with
`save`/`load`). They are deliberately varied in application framing — queue, cart,
settings, autosave, checkpoint, downloads, inventory, notifications, ledger,
sessions, preferences, journal — and deliberately identical in the interface they
demand. A run uses the first `--tasks` entries in file order.

This is a correlated sample of one programming problem, not a random sample of
applications and not a measurement of AI coding ability in general. Shrinking
samples are represented on purpose: several tasks describe removals, prunes and
drains, which is the shape that exposes in-place rewriting.

The task text, the shared interface statement and the public functional test are
fixed in the runner. They are not varied per run.

## Two-stage protocol

```text
  task text
     |
     v
  generation (same prompt, same budget)  -->  generated.py
     |
     v
  pre-scan on the public scenario  ------------------------+
     |                                                     |
     |  functional failure: excluded from the arms         |
     v                                                     |
  baseline arm                 powercut arm                |
  turn 1..N: functional test   turn 1..N: crash             |
  feedback only                counterexamples             |
     |                              |                      |
     v                              v                      |
  final score: public + held-out, same verifier  <----------+
```

1. **One generation per task.** A single agent call produces a module. The reply
   must contain a `save` definition that compiles; otherwise the task is recorded
   as `unusable` with the raw reply kept, and it is not silently retried.
2. **Pre-scan.** The generated module is scanned from scratch on the public
   scenario. Only a module that passes the ordinary functional check enters the
   paired stage, so the arms always start from code that works when nothing
   interrupts it. The initial row is kept either way.
3. **Paired arms.** Both arms start from the same generated source and get
   `--turns` fresh single-turn reviews. Which arm runs first alternates by task
   index so that ordering effects are not concentrated in one arm. Each arm runs
   exactly the configured number of turns even if an early candidate passes, so
   the turn budget is equal by construction.
4. **What differs.** The baseline prompt contains the functional test and its
   result plus the current source. While the current candidate fails the public
   scan, the Powercut prompt instead contains the recorded counterexample: the
   trace with source lines, the bytes on disk at each failing boundary, what two
   restarts observed, and which committed records are gone. Once a candidate
   passes, both arms receive the same functional review, so the extra evidence
   only ever arrives where there is a verified failure to show. Nothing else
   differs.
5. **Scoring.** The final source of each arm is scanned from scratch by the same
   verifier used everywhere else, on the public scenario, and then on the
   held-out scenario. The held-out result is never fed back to either arm.

## Metrics

These are the fields in each row of `results.json` / `results.csv`. They are
defined here; their values belong to a run.

| Field | Definition |
| --- | --- |
| `functional` | the module round-trips its own snapshot in a fresh process, without fault injection |
| `status_public` | campaign verdict on the public scenario: `pass`, `fail`, `unsupported`, `inconclusive`, or `unusable` for an unparseable generation |
| `status_heldout` | the same verdict on the held-out scenario; present on final rows only |
| `final_pass` | `status_public == pass` and the held-out verdict is absent or `pass` |
| `failed_points_public` | number of boundaries with verdict `fail` on the public scenario |
| `failed_points_heldout` | the same on the held-out scenario |
| `boundaries` | number of persistence boundaries discovered on the public scenario |
| `repaired` | the initial module had at least one failing boundary and the final module reaches `final_pass` |
| `regression` | the initial module passed and the final module does not reach `final_pass` |
| `turns` | agent calls made for that row |
| `input_tokens`, `output_tokens` | summed reported usage across those calls; null when the harness reported none |
| `inference_s` | summed wall time of the agent calls |
| `cost_usd` | the harness's own cost estimate for those calls, not an invoice |
| `model_reported` | the model alias the harness reported; Nexus Auto chooses the backend |
| `verification_run`, `heldout_run` | run ids of the campaigns that produced the verdicts |

The summary block aggregates per arm: `n`, `final_pass`, a status histogram,
`functional_failures`, `failed_points`, `repaired`, `regressions`, `turns`,
tokens, `cost_usd` and `inference_s`. It also carries the generation totals:
`generated_total`, `generated_functional`, `generated_functional_rate`, and
`generated_with_crash_failures` (generated modules that passed the functional test
and still failed at least one boundary).

## Reading the artifacts

```text
.powercut/bench-<stamp>/
  results.json                 rows, summary, methodology block, limitations block
  results.csv                  the same rows, flat, one per task and arm
  <task>/
    generate.prompt.md         exact generation prompt
    generate.events.jsonl      redacted raw harness event stream
    generate.agent.json        reported alias, tokens, cost, timings
    generated.py               the generated module
    generated.json             its pre-scan (public, without held-out)
    baseline/  powercut/
      turn-<N>.prompt.md       exact prompt for that turn
      turn-<N>.py              candidate returned by that turn
      turn-<N>.verification.json
      turn-<N>.events.jsonl
      turn-<N>.agent.json
      final.py                 the final source that was scored
      final.json               final public + held-out verdicts
```

`results.json` is checkpointed after every row, and its `status` is `running`
until the run finishes; a `budget-exhausted` value means the spend cap stopped it.
An interrupted run is incomplete even if some rows passed. Per-boundary repeat
counts are recorded in each campaign's `report.json` (`meta.repeats`), not in the
summary block.

## Interpreting a run

- Quote a rate only with its denominator, and count `unsupported` and
  `inconclusive` separately from `fail`. An infrastructure error is not a defect
  in the candidate.
- `failed_points` counts boundaries, and distinct boundaries can share one root
  cause. Do not read the count as a severity score.
- A generation that fails the functional test is excluded from the arms; say so
  when reporting, because it changes what the arms' denominators mean.
- A zero initial failure count leaves no repair rate to estimate. Report the
  observation, not a ratio over zero.
- Both arms pay for instrumented verification, so per-arm elapsed time is not an
  estimate of what adopting Powercut costs. Instrumentation cost is a separate
  measurement, recorded per campaign in `timing.overhead_ratio`.
- Generation is nondeterministic. Re-running the same task bank with the same
  prompts will produce different modules, different boundary counts and different
  costs. A single run supports a statement about that run.

## What would change the conclusions

Larger task banks, tasks with interfaces other than whole-snapshot replacement, a
second harness or a fixed backend model, an arm that receives equally long
non-crash feedback (to separate evidence from prompt length), and a power-loss
fault model, which would make flush correctness measurable and would likely
change which candidates pass. None of these are implemented; the
[roadmap](../ROADMAP.md) scopes them.
