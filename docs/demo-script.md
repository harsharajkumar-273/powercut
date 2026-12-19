# Demo script (2 minutes)

Record this in your own voice. No generated audio, voiceover or AI video — the
narration below is a script to read aloud, not a file to synthesise.

Target: a cold viewer understands the product by 0:20, sees the real TinyDB bug
first, watches the Stop hook block and then release an agent, and hears the honest
benchmark result before the close. Everything on screen comes from a real run; no
number is typed by hand.

## Before recording

```bash
cd ~/code/powercut                               # or wherever you cloned it
python -m pytest examples/order_desk -q          # 6 passed
python -m powercut scan --target tinydb --scenario shrink   # FAIL: 2 of 6 boundaries
python -m powercut scan --target unsafe_json     # FAIL: line 16, ORD-101/102 lost
python -m powercut scan --target atomic_json     # PASS: 5 boundaries

# Stop hook, blocked then released (use --sandbox docker on macOS, local on Linux)
printf '{"cwd":"%s","session_id":"demo","stop_hook_active":false}' "$PWD" \
  | python3 -m powercut.stop_gate --target fixtures/unsafe_json/store.py --sandbox docker
printf '{"cwd":"%s","session_id":"demo-safe","stop_hook_active":false}' "$PWD" \
  | python3 -m powercut.stop_gate --target fixtures/atomic_json/store.py --sandbox docker

python -m powercut routes                        # 82 calls, 259 messages, three models

# Stop hook on a fresh folder outside this repo (20 seconds on screen):
scripts/foreign_demo.sh                           # block → verified → silent (cache)
```

Clear `.powercut/gate/` between rehearsals if you want the hook to re-run instead of
hitting the content-hash cache.

## Beat sheet

| Time | On screen | Say (in your own voice) |
| --- | --- | --- |
| 0:00 | Terminal: `powercut scan --target tinydb --scenario shrink`, scrolled to the failing boundary | "This is a real bug in TinyDB 4.8.2, straight from the pinned PyPI wheel. It rewrites its JSON file in place, so a crash at the right write boundary leaves a complete new object followed by the stale tail of the old one. The store no longer parses, and the committed orders are gone. Six boundaries, two fail." |
| 0:15 | `powercut scan --target unsafe_json` output | "Powercut is a crash verifier for local persistence code. It traces every file syscall, discovers each persistence boundary, kills the process there, restarts it, and checks whether committed data survived. This is a process-crash model — power loss is not simulated." |
| 0:30 | Terminal: the `unsafe_json` failure block | "Here is the minimal version of that defect. Three boundaries, one fails: `open(..., 'w')` truncates the file at line 16 before anything is written. ORD-101 and ORD-102 are lost, and a fresh restart cannot read the store at all." |
| 0:45 | Stop hook output for `fixtures/unsafe_json/store.py`: `{"decision": "block", ...}` | "Now the same check runs inside the agent's loop, as a Claude Code Stop hook. When the agent tries to finish, the hook runs `powercut verify`. The unsafe store is blocked and the agent gets the verdict — boundary, source line, lost records — so it cannot stop while its code still loses data." |
| 1:02 | Stop hook output for `fixtures/atomic_json/store.py`: `verified` (second run silent) | "On a store that stages a temporary file, fsyncs it, renames it over the old one and fsyncs the directory, the hook releases with verified. A second stop is served from the content-hash cache. The repair agent itself runs in oneshot mode with all tools disabled and never sees the held-out scenario, so it cannot weaken the verifier." |
| 1:14 | `scripts/foreign_demo.sh`: fresh temp folder, `.claude/settings.json` added, hook blocks `orders.py` with line 15 and lost ORD-101/102, then releases the fixed store | "And it is not tied to this repository. A fresh folder, one settings file, and the Stop hook runs on an ordinary order store: it blocks with the failing boundary and the lost records, then releases once the store is fixed. Twenty seconds to add it to someone else's project." |
| 1:18 | `powercut routes` output, or the benchmark view | "The honest results: across 44 Nexus generations, 40 were usable, and 2 of 40 — 5 percent, with a wide 95 percent interval of 1.4 to 16.5 — passed their round-trip tests and still lost committed data under a crash. In the paired repair experiment there was no difference: the baseline arm repaired 1 of 1, the Powercut-assisted arm repaired 2 of 2. The value is the counterexample and the gate, not a faster fix." |
| 1:40 | `powercut routes` table | "Every agent call goes through Fireworks Nexus: Claude Code with the model alias `auto`. Nexus Auto chose the backend per request, and `powercut routes` replays the recorded event streams to show which Fireworks model actually served each message. `deepseek-v4p1-flash-1017-ultrafast` carried 62.2 percent of messages, `glm-5p3` 32.8 percent, and `deepseek-v4p1-flash-1214-ultrafast` 5.0 percent — 82 calls, $12.86 total. That observable routing is my favourite Nexus feature. Powercut: crash the code before your users do." |

## What must be said out loud

- The fault model is a **process crash**, and power loss is **not** simulated.
- The repair agent cannot weaken the verifier: in the default mode it has **no tools**
  and can only return text; the held-out contract is never shown to it.
- Nexus Auto chose the backend model; we report the alias, the served-model ids the
  gateway returned per message (`powercut routes`), and the measured cost, and we do
  not claim to know why a model was selected.
- Favourite Nexus feature, in one sentence: **`powercut routes`** — Nexus Auto's
  routing is observable per message, so the same evidence bundle shows which Fireworks
  model served each turn, what it cost, and how much of the work each model carried.

## Required in the submission

- [ ] Public repository, working install, `README.md` quick start.
- [ ] Demo video with the beats above, recorded in your own voice.
- [ ] Nexus usage shown honestly (CLI + reported telemetry artifacts).
- [ ] Statement of the favourite Nexus feature (per the official video guide).
- [ ] Built during the competition with a coding agent connected through Nexus.
