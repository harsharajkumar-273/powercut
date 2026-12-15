I'll read the tracer, worker, and runner files first.
I've read all three files. Let me check the oracle (used for verdicts) since finding #5 depends on `evaluate`/`summarize` semantics, plus the workspace snapshot helpers.
All three files reviewed, plus `oracle.py` and `workspace.py` since the runner's verdict logic delegates to them. Findings below, ranked by severity within each question.

# Tracer/worker/runner correctness review

## 1. Descriptor leaks

**No leak found on any path.** I traced every route and each one is covered:

- `trace()` (tracer.py:342-366): `annotate_fd` is opened at tracer.py:345 immediately before the `try`, so the `finally` at tracer.py:364-366 always closes it — including the `stop == []` early return (tracer.py:349-350) and the non-Linux guard (tracer.py:347-348). If `os.open` itself fails, no fd exists to leak.
- The `except Unsupported` path never escapes `_watch` (tracer.py:292-293), so the `with tempfile.TemporaryFile()` block at tracer.py:352 still closes `capture`/`error`, and the child is still reaped by `_watch`'s own `finally` (tracer.py:294-296).
- Unexpected exceptions (e.g. `OSError` from `os.write(annotate_fd, ...)` at tracer.py:276 or `os.listdir` in `_Files.__init__`) also pass through both `finally` blocks before propagating; the runner catches `OSError` at runner.py:342, so nothing is stranded.
- fd 3 handoff (tracer.py:186-194): every case is handled — `extra_fd == 3` (skip dup, mark inheritable, `closerange(4, …)`), `extra_fd > 3` (dup2 to 3, original closed by `closerange`), `extra_fd is None` (`closerange(3, …)` closes the temp-file fds). The `os.open` close-on-exec flag problem is correctly neutralized by `set_inheritable` before `execvpe`. The child can never return from `_child` (exec or `os._exit(127)` at tracer.py:204-206), so the child can't fall through into the parent's cleanup with a doubled fd table.
- The worker holds fd 3 for its lifetime, but every exit path (normal exit, SIGKILL, `_exit(127)`) closes it; the parent closes its copy at tracer.py:366 only after `_watch` has reaped the child. No window where the annotate file outlives its holders unintentionally.

One non-leak observation: stderr from the worker is only surfaced for `error`/`unsupported` (tracer.py:361-363); on `diverged`/`timeout` it is read into nobody. Diagnostic loss, not a leak.

## 2. `_terminate` blocking / wrong reaps

**Wrong reaps: not possible.** `_terminate` (tracer.py:223-229) calls `waitpid` with an explicit pid in a single-threaded parent that is also the only reaper, so it can neither reap a sibling nor a recycled PID. The `reaped` flag is accurate on every path: set at tracer.py:240 and 249 (child exited, already reaped by `_wait`), at tracer.py:284 (reaped inside `_terminate`), and correctly left `False` on the stopped-but-live returns (tracer.py:243, 257, 278, 281, 287) so the `finally` terminates. PID recycling is additionally impossible while the unreaped zombie pins the PID.

**"Child already gone":** unreachable in the current call graph — every `_terminate` call site has the child stopped (not yet reaped) or running. If it ever were a zombie, `kill(2)` on a zombie succeeds (signal dropped) and `waitpid` reaps it, returning its *original* exit status, so `_terminate` would return `False` and surface as `"kill not confirmed"` (tracer.py:286-287) → inconclusive in the runner. Safe failure mode.

**Can it block forever: yes, in one case.** `waitpid(pid, 0)` at tracer.py:227 has no deadline, unlike `_wait`. If the child sits in uninterruptible sleep (D state — hung FUSE/NFS backing, a device write that never completes), SIGKILL stays pending until the syscall returns, and `_terminate` blocks the whole campaign indefinitely. The design intent (never leak a process) is right, but there is no watchdog; a deadline-exceeded log or a fallback after a grace period would make the hang observable. Severity: medium-low in a local-disk container, unbounded in general.

Also verified: SIGKILL kills a tracee in ptrace-stop and in group-stop, including the pre-`SETOPTIONS` "expected exec stop" path (tracer.py:242-243) where `EXITKILL` isn't yet in force.

## 3. The `pending` state machine

**No mispairing found; the design fails closed.** Three properties hold:

- Every syscall **entry** stop unconditionally overwrites `pending` (tracer.py:262-265), including unknown syscalls (`op` → `None`). With `PTRACE_SYSCALL`, entry/exit stops strictly alternate after the initial exec SIGTRAP (which is consumed at tracer.py:242 and is not a syscall stop), so a `pending` can only ever pair with the exit of the syscall that set it.
- Signal-interrupted syscalls: the failed exit reports `-ERESTARTSYS` and is skipped (`failed` → `continue`, tracer.py:267-269); a restart produces a fresh entry stop that overwrites `pending`. A signal-delivery stop would report `WSTOPSIG` without `0x80` and is rejected at tracer.py:256-257 as `unsupported` — it is *never* silently stepped over, which is what eliminates the classic mispairing hazard.
- `PTRACE_EVENT` stops: none can occur, because `SETOPTIONS` (tracer.py:244) sets only `TRACESYSGOOD | EXITKILL` — no `PTRACE_O_TRACEEXEC/CLONE/FORK/EXIT`. `execve` isn't in `_TABLES`, so entry sets `pending = None` and the post-exec exit stop is skipped; a *second* exec mid-workload is therefore traced through harmlessly rather than confusing the pair. `GET_SYSCALL_INFO` kind 0 and unknown archs raise `Unsupported` (tracer.py:260-261, 288-289).

Two fragility notes (low severity, currently safe):

- **Stale `pending` on failed exit** (tracer.py:267-269): `pending` is not cleared when `failed` is true. Today this is benign because the next entry always overwrites, but the invariant is implicit — if anyone ever adds stop types that resume with `PTRACE_SYSCALL` without an intervening entry (e.g., tolerating group-stops), a stale `pending` could pair with a later *successful* exit of a different syscall. Clearing `pending` in the `failed` branch would make the invariant local.
- Path arguments for `rename`/`unlink` are read via `PEEKDATA` at **entry** (tracer.py:129-136); the string could change between entry and exit (TOCTOU with a concurrent writer outside the traced child). In this single-process fault model that can't happen, but it's an assumption, not an enforcement.

## 4. Stop-prefix comparison / shorter traces

**A literally shorter replay cannot silently pass — the code notices.** The kill fires only when `len(events) == len(stop)` *and* every event matched element-wise (tracer.py:279-287). If the replay emits fewer events and then exits: exit code 0 → `"diverged", "worker exited before requested boundary"` (tracer.py:253-254); nonzero exit → `"error"` (tracer.py:250-252); hangs → `"timeout"`. All of those are non-`killed`, and the runner maps every non-`killed` status to `unsupported`/`inconclusive`, never pass (runner.py:291-296). The empty-prefix case is also guarded (tracer.py:349-350).

**What the code would NOT notice — and this is the real residual risk (medium):**

- **Post-boundary divergence is invisible by construction.** The replay is SIGKILLed the instant the prefix matches, so a replay that would have produced different events *after* index k is accepted as a valid kill at boundary k. That's inherent to prefix-killing, but it means "killed at boundary k" asserts nothing about the replay's remaining behavior.
- **The event abstraction is content-blind.** A `write`/`writev` event records only path and byte count (tracer.py:173-174) — no offset (only `pwrite` records one, tracer.py:149-150) and no content. A replay that *overwrites* where discovery *appended* the same number of bytes matches. Temp files are aliased positionally as `<tmp:N>` by an 8-char-name heuristic (tracer.py:160-166), so a replay operating on a different actual temp file still matches. `open_create` doesn't record mode/flags. Any of these lets a behaviorally different replay count as the same boundary, and nothing downstream detects it.
- The runner correctly avoids one trap here: it builds `prefix` from `raw = discovery["events"]` (runner.py:237, 241, 278), not from the `report["trace"]` copies that carry extra `index`/`line` keys (runner.py:239) — those would never compare equal.

Discovery-side under-tracing (a shorter *discovery* trace) is partially netted by the coverage self-check (runner.py:251-265), which compares disk changes against traced paths — though it only sees *changed* files, so a same-bytes rewrite in discovery that the replay skips would shift indices and surface as `diverged`, which is noticed.

## 5. Runner: crashed attempt → apparent pass

**One real pass-masker found (high): recovery-not-readonly never gates a verdict.** `recover()` measures whether the load restart mutated the data directory (runner.py:157-170), but that result is only *recorded*, never enforced:

- In the crash loop, `readonly` is merged into the attempt dict after `evaluate` has already decided the status (runner.py:299-303). An attempt where the *observation itself* rewrote storage — e.g. a store that lazily repairs/compacts on `load()` — is still judged `pass`, because both restarts then read the same, post-repair state matching `contract.allowed`.
- At campaign level, only the **seed** `recovery_readonly` failure is folded into the verdict (runner.py:335-336); `recovery_readonly_after_save` (runner.py:224) is recorded but excluded from `extra` (runner.py:333-334). So a mutating load discovered as early as the functional check still doesn't downgrade the campaign.

Fix direction: append `readonly["status"]` failures to the attempt verdict and to `extra`, mirroring the seed check.

**Checked and found sound** (explicitly, not padding):

- Every non-`killed` stop status becomes `unsupported`/`inconclusive`, never pass (runner.py:290-296); `summarize` then downgrades the campaign since `unsupported`/`inconclusive` are in the failing set (oracle.py:113-115).
- `_read_load` is conservative in the right direction: non-`complete` status, unparseable stdout, empty stdout, and non-dict records all yield `None` → `FAIL` in `evaluate` (runner.py:48-62; oracle.py:43-50); `unsupported` escalates to a `WorkspaceError` (runner.py:50-51).
- The functional gate requires both exit 0 and the `ack` byte-string, and a failed gate ends the campaign `inconclusive`, not pass (runner.py:216-227).
- Pre-attempt state verification catches a bad reset (runner.py:287-288); the discovery gate requires `complete` + `ack` + non-empty trace (runner.py:242-249); coverage gaps downgrade to `inconclusive` via `summarize` (runner.py:260-265, oracle.py:113-115).
- One aggregation wart worth knowing (not a pass risk): two attempts that are both `inconclusive` for *different* observed reasons (e.g. one `timeout`, one `diverged`) both have `recovered = None`, so `outcomes` compares equal and the point is labeled `reproducible: True` with a single status (runner.py:307-317).

## Summary, ranked

| # | Severity | Location | Issue |
|---|----------|----------|-------|
| 1 | High | runner.py:224, 299-303, 333-336 | Recovery that mutates storage never gates attempt or campaign verdicts — crashed attempt can be an apparent pass |
| 2 | Medium | tracer.py:148-153, 162-166, 173-174 | Event abstraction drops write offset/content and real temp names; a behaviorally different replay can match the stop prefix undetected; post-boundary divergence unobservable by design |
| 3 | Medium-low | tracer.py:223-229 | `_terminate` has no deadline; a D-state child blocks the campaign forever |
| 4 | Low | tracer.py:267-269 | Stale `pending` on failed syscall exit — safe today (entry always overwrites, unexpected stops bail at tracer.py:256-257) but the invariant is implicit |

Categories with nothing wrong found: descriptor/process leaks (all paths, including fd 3 handoff), wrong-process or premature reaps in `_terminate`, and actual mispairing in the `pending` state machine.