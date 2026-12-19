# Nexus integration

How Powercut invokes a coding agent through the Fireworks Nexus CLI, what each
mode can and cannot do, and exactly which evidence is recorded per call.

Powercut never talks to a model endpoint itself. It runs a harness — Claude Code —
through the `nexus` CLI, reads what the harness reports, and stores that. It does
not infer routing.

## Prerequisites

| Requirement | Check |
| --- | --- |
| `nexus` CLI on `PATH`, signed in | `nexus status --json` |
| Claude Code (`claude`) installed and on `PATH` | `which claude` |
| Nexus reports the inference host as `api.fireworks.ai` | `powercut doctor` |

`powercut doctor` prints the Nexus line as a warning, not a hard requirement: the
verification path never needs it. The gate is in
[`powercut/agents/nexus.py`](../powercut/agents/nexus.py), and it is stricter than
"the CLI exists":

- `auth.signedIn` must be `true`;
- `perHarness` must report the harness as installed, and `claude` must resolve on
  `PATH`;
- `residency.inferenceHost` must be exactly `api.fireworks.ai`, otherwise the call
  is refused rather than sent somewhere unexpected.

Signing in is the user's job: `nexus login`. The CLI's own credential store holds
the key; Powercut never reads, prints or copies it.

## Two invocation modes

```bash
claude -p --output-format stream-json --verbose \
       --model auto --strict-mcp-config --no-session-persistence \
       --max-budget-usd=<usd> \
       --tools ""                                   # oneshot (default)
```

`--tools ""` removes the tool set entirely: the agent can only return text. That
single flag is what enforces *the repair agent cannot weaken the verifier* — not a
policy document, not a review step. With no tools it cannot read the contracts,
edit the oracle, inspect the held-out scenario, or touch the recorded evidence.

```bash
claude ... --tools Read,Write,Edit,Bash,Glob,Grep \
           --permission-mode acceptEdits --add-dir <workspace>   # tools
```

`tools` mode exists for richer agent behaviour and is explicitly weaker: the
harness runs on the host, so the host filesystem is reachable in principle. Use it
only in a disposable checkout. Whatever either mode returns is untrusted input: it
is written to a fresh run and re-verified from scratch.

Additional flags that are always set: `--strict-mcp-config` (no ambient MCP
servers), `--no-session-persistence` (no resumed context between calls), and
`--model auto` (Nexus Auto chooses the backend model). The prompt goes in on
stdin; the process environment is reduced to an allowlist — `PATH`, `HOME`,
`USER`, `LOGNAME`, `LANG`, `LC_ALL`, `SHELL`, `TERM` — so unrelated variables in
the developer's shell are not inherited.

## What is recorded per call

Every call yields an `agent.json` and, when an evidence path is given, a redacted
raw event stream (`agent-events.jsonl`). Fields that come from the harness:

| Field | Source in the stream | Note |
| --- | --- | --- |
| `model_reported` | `system/init.model` | the alias the harness reports; `auto` |
| `models_observed` | `assistant.message.model` | the backend model id the gateway stamps on each message, counted per model with its message input/output tokens |
| `tools`, `mcp_servers` | `system/init` | proves the tool set actually granted |
| `steps` | `assistant.tool_use` blocks | empty in `oneshot` mode |
| `turns` | `result.num_turns` | |
| `input_tokens`, `output_tokens`, `cache_read_tokens` | `result.usage` | |
| `cost_usd` | `result.total_cost_usd` | the harness's estimate, not an invoice |
| `duration_api_ms` | `result.duration_api_ms` | |
| `model_usage` | `result.modelUsage` | per-alias usage as reported |
| `is_error`, `stop_reason` | `result` | |
| `wall_s`, `exit_code` | measured locally | |

Added by Powercut: `agent` (`Claude Code`), `mode`, `requested_model` (`auto`),
`gateway` (the inference host Nexus reported), `nexus_cli` (CLI version),
`prompt_sha256`, `text_sha256`, `reply_chars`, and a `routing_note` describing what
is and is not observable. The raw stream is passed through a redactor that removes
`fw_…`/`sk-…` tokens, `authorization`/`bearer`/`api_key` patterns and absolute home
paths before it is written.

### Routing: observed, never inferred

`auto` is the only alias this account can request. `nexus model list --json`
returns `count: 1`, and asking for a specific id fails with "Model … isn't in this
account's model list", so a *requested*-model comparison is impossible here. The
served model is still observable: `assistant.message.model` names the backend on
every message. `models_observed` aggregates that, and `scripts/routing_report.py`
replays every saved stream to print it (see the README for the current split across
82 calls and three models).

What is deliberately not recorded: claims about why a backend model was chosen.
Powercut reports which model served each message, and the tokens and cost attached
to it, then stops. Cost is reported by the harness per requested alias, so a
multi-model call is apportioned by message share and marked apportioned.

## Where the agent sits in the pipeline

```text
  failing run  --->  powercut/agents/feedback.py  --->  prompt.md
     (report)          trace + lines + bytes at the
                       crash + observed recovery
                                                        |
                          powercut/agents/nexus.py  <---+
                          (claude through nexus)
                                                        |
                                                        v
                                             candidate source (text)
                                                        |
                       never trusted, never imported in-process
                                                        v
             powercut/verify.py: fresh campaign, public scenario
             powercut/verify.py: fresh campaign, held-out scenario
                                                        |
                                     both pass -> accepted, else next iteration
```

`feedback.repair_request` builds the prompt from the recorded report only: the
fault model statement, the interface, the scenario notes, each failing boundary
with its syscall, path and source line, the decoded bytes on disk at the crash,
the states two restarts observed, and the current source. It does not paraphrase a
guess, and on a second iteration it adds the previous attempt's still-failing
boundaries.

## Repair loop

`powercut repair <run_id>` ([`powercut/agents/repair.py`](../powercut/agents/repair.py)):

- bounded iterations (`--iterations`, default 2) and a spend cap
  (`--max-usd`, default 1.50); the remaining budget is passed to the harness as
  `--max-budget-usd` on each call;
- per iteration it writes `prompt.md`, `store.py`, `store.patch`, `agent.json`,
  `agent-events.jsonl` and `verification.json` under
  `<run>/repair/iteration-<N>/`;
- each candidate is verified **from scratch** on the failing public scenario and
  on the held-out scenario, which the agent never receives;
- `repair/summary.json` records `verified`, `iterations`, `spent_usd`,
  `model_reported` and a per-candidate breakdown with run ids;
- exit code 0 only if a candidate is verified on both scenarios. Otherwise the
  original failure stands and is reported as standing.

### Several candidates per iteration

`--candidates N` (default 1) asks for N patches **in parallel** at the start of
each iteration and divides the remaining budget between them. Candidates are
verified one at a time in request order; the first that passes the public and the
held-out scenario is accepted and the rest of the batch is not verified. A
candidate is never accepted on a vote or a majority — every patch is judged from
scratch by the same verifier. With `N > 1` the artifacts live under
`<run>/repair/iteration-<N>/candidate-<K>/`, and the accepted candidate is also
copied to `<run>/repair/iteration-<N>/` so existing readers find it; with
`N = 1` the layout is unchanged.

Why it exists: when inference is fast, buying several independent patches in one
round trip costs a few seconds more than one and gives the verifier several
chances to see a correct patch in the first iteration. It is the only place the
loop is parallel; the verifier stays sequential and deterministic. The unit tests
in `tests/test_repair.py` cover concurrency, shared budgeting, first-pass-wins
ordering, artifact layout, and the default single-candidate behaviour; the real
Nexus run is the same command with `--candidates 3`.

Recorded run: the unsafe writer was repaired in 2 iterations for $0.100 of
inference, with the second candidate passing the public and the held-out scenario
and the first one rejected. The evidence is
`.powercut/runs/<run_id>/repair/summary.json` plus the per-iteration directories;
the run store is git-ignored, so those files exist only on the machine that ran
the loop.

## Benchmark use

[`powercut/benchmark/runner.py`](../powercut/benchmark/runner.py) calls the same
`ask()` for generation and for both arms, so model configuration, mode and turn
budget are identical across arms and across tasks. Each call writes its own
`*.events.jsonl` and `*.agent.json`, which is what makes a reported row auditable
against the harness rather than against the runner's own summary. See
[benchmark-methodology.md](benchmark-methodology.md).

## Failure behaviour

- `nexus` missing, not signed in, harness missing, or a non-Fireworks inference
  host: `available()` returns a reason and the command exits 2 without calling a
  model.
- Harness timeout: a `RuntimeError` naming the timeout; the repair loop records it
  in `summary.json` and stops.
- Non-zero exit with no text: `RuntimeError` with the redacted stderr tail.
- A reply with no compilable `save()` definition: the iteration is recorded as
  `unusable`, and the loop continues to the next iteration rather than accepting a
  partial answer.

The Nexus CLI version used for every recorded call is stored per call in
`agent.json` (`nexus_cli`); a different CLI version is visible there rather than
being averaged away.
