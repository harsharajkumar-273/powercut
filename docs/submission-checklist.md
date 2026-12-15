# Submission checklist

The Fireworks Ultra-fast Buildathon deliverables and rule compliance, marked as
what exists now versus what is still outstanding.

Convention: `[x]` means the item exists in this tree and was checked; `[ ]` means
it is outstanding, with the specific gap named. Nothing here is aspirational — if
an item is unchecked, it does not exist yet.

Checked on 2026-12-15 against the working tree, locally, on macOS.

## 1. Public repository

- [x] `.gitignore` excludes run artifacts, secrets, virtualenvs, bytecode and
  `node_modules` (`.powercut/`, `.env*`, `.venv/`, `__pycache__/`, `*.pyc`,
  `.DS_Store`, `node_modules/`, `dist/`).
- [x] The package installs and exposes its CLI. Verified in a temporary copy of
  the tree: `pip install -e .` builds `powercut-0.1.0` and `powercut --help`
  lists all eleven subcommands (`scan`, `verify`, `suite`, `reproduce`, `report`,
  `runs`, `doctor`, `repair`, `benchmark`, `serve`, `selfcheck`).
- [x] `LICENSE` exists (MIT), and `pyproject.toml` declares the same licence
  (`license = { text = "MIT" }`); the README closes on the same statement.
- [ ] **First commit.** The repository is initialised on branch `main` with zero
  commits; every top-level entry, including this document, is still untracked.
- [ ] **Public remote.** No remote is configured.

## 2. README

- [x] `README.md` exists and resolves the `readme = "README.md"` reference in
  `pyproject.toml`.
- [x] It carries the required substance: what is proven, install and `doctor`,
  quick start, a real failing and a real passing campaign with recorded output,
  the contract as a list of obligations, the results table with the declared
  expectations in [`fixtures/manifest.json`](../fixtures/manifest.json), the
  instrumentation cost, the TinyDB reproduction with a byte-level excerpt, the
  repair transcript including the rejected iteration, the Nexus disclosure, the
  fault-model statement with out-of-model constructs, the limitations list, prior
  art, and the repository layout.
- [ ] **A final read against the finished tree.** On the last check the README
  still said `powercut agents/nexus.py` where it means
  [`powercut/agents/nexus.py`](../powercut/agents/nexus.py), and its demo figures come
  from runs earlier than the current run store; both should be re-checked when the
  code stops moving.

## 3. Demo video

- [x] A timed beat sheet with the required elements exists:
  [demo-script.md](demo-script.md) — ten timed beats plus the statements that
  must be said out loud and the pre-recording commands.
- [ ] **The recording itself.** Not produced.
- Required elements, from the script: a real `scan` that fails and shows the lost
  records; the boundary attributed to a source line; a real `scan` that passes;
  the crash matrix where every cell is a real kill and a real restart; the repair
  loop where an iteration is rejected and a later one is verified on the held-out
  scenario; the benchmark view; and the upstream TinyDB run.
- Required disclaimers on camera: the fault model is a process crash and power
  loss is not simulated; the agent cannot weaken the verifier because in the
  default mode it has no tools and never sees the held-out scenario; Nexus Auto
  chose the backend model and only the reported alias and measured cost are
  claimed.

## 4. Nexus usage evidence

- [x] Every agent call records its own evidence: `agent.json` (reported model
  alias, `tools` and `mcp_servers` as the harness reported them, turns, input and
  output tokens, `total_cost_usd`, `duration_api_ms`, wall time, prompt and reply
  hashes) and a redacted raw event stream (`agent-events.jsonl`).
- [x] The repair loop is recorded end to end: `repair/summary.json` plus one
  directory per iteration with `prompt.md`, `store.py`, `store.patch`,
  `agent.json`, `agent-events.jsonl` and `verification.json`. The verified run on
  the unsafe writer took 2 iterations for $0.100, with iteration 1 rejected and
  iteration 2 passing both the public and the held-out scenario.
- [x] The benchmark records per-turn prompts, candidates, telemetry and verdicts,
  aggregated into `.powercut/bench-*/results.json` and `results.csv`.
- [ ] **A publishable copy of the evidence.** `.powercut/` is git-ignored, so none
  of the above is in the repository. Either commit a redacted extract (repair
  `summary.json`, the `agent.json` files, the `results.json` summary block) or
  state precisely which commands regenerate it.
- [ ] **Build-window usage evidence** for the registered account (dashboard
  screenshot or export showing the models used and the spend), kept outside the
  repository if it contains account details.

## 5. Reproducibility

- [x] `python -m powercut doctor` reports python, docker, local ptrace, fixture
  count, Nexus and disk, and gates on the essentials.
- [x] `python -m powercut suite` runs the ten control campaigns and checks each
  against its independent expectation in `fixtures/manifest.json`.
- [x] `python -m powercut selfcheck` asserts the negative control is caught, the
  positive control is cleared, and the failure replays deterministically.
- [x] `python -m powercut reproduce <run_id> [--point <id>]` replays a recorded
  campaign and compares every boundary id.
- [x] `requirements.txt` pins `tinydb==4.8.2` by sha256, so the upstream
  reproduction cannot silently change.
- [x] The engine image is tagged by a fingerprint of `powercut/**/*.py`,
  `Dockerfile` and `requirements.txt`, and the digest is recorded per report.
- [x] The engine-free test set passes locally; the tracer and end-to-end tests
  require Linux and are skipped elsewhere by design.
- [ ] **CI has never run on a remote.** `.github/workflows/ci.yml` defines unit,
  engine (tracer tests, self-check, control suite, expected-failure gate) and
  docker-image jobs, but it has only been read, not executed on GitHub.

## 6. Rule compliance

- [x] Built during the competition with a coding agent connected through Fireworks
  Nexus: the agent-written store in [fixtures/nexus_orders/store.py](../fixtures/nexus_orders/store.py)
  carries the sha256 recorded in the run report, the repair loop's candidates come
  from the same route, and the rule's "which parts were developed during the event,
  and which agent" is answered with per-session evidence in
  [nexus-development.md](nexus-development.md).
- [x] No fabricated measurements: every number in [PROGRESS.md](../PROGRESS.md) and in
  the docs comes from an artifact under `.powercut/`, and the docs point at those
  artifacts instead of restating figures that change.
- [x] The fault model is stated as process crash everywhere, including inside the
  report JSON, and power loss is named as out of model.
- [x] Prior art is acknowledged (ALICE, CrashMonkey, Ferrite, LazyFS, Antithesis,
  PromptCrash) with no novelty claim over combining fault injection and repair:
  see [limitations.md](limitations.md).
- [x] Routing claims are limited to what the gateway reports: the alias (`auto`,
  the only requestable one on this account) plus the served model id per assistant
  message, aggregated by `powercut routes`. No claim is made about *why* Auto chose
  a model, and the missing per-model comparison is stated in
  [limitations.md](limitations.md).
- [x] The "favourite Nexus feature" answer is written down: `powercut routes`, which
  turns Nexus Auto's hidden routing into an auditable table from the event streams
  already on disk.
- [ ] **Statement of the favourite Nexus feature**, which the official video guide
  asks for. Listed in the demo script's requirements, not yet written down.
- [ ] **Final rules pass.** Re-read
  [the rules](https://ultra-fast-buildathon.fireworks.ai/rules) and
  [what to submit](https://ultra-fast-buildathon.fireworks.ai/what-to-submit)
  against the finished repository immediately before submitting; this checklist
  reflects the rules as understood during the build, not as re-verified after it.

## Blockers, in order

1. Create the first commit and push to a public remote.
2. Record the demo video against live runs.
3. Commit a redacted evidence bundle for the Nexus calls.
4. Run CI on the remote and fix whatever the engine job surfaces.
5. Re-read the README and this checklist against the frozen tree; the working copy
   has moved while these documents were being written.
