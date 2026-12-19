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

# Recorded repair timings for the "ultra-fast" line (from repair/summary.json):
#   2 iterations: 23.04 s · 1 iteration: 21.06 s  (crash found → verified fix)
```

Clear `.powercut/gate/` between rehearsals if you want the hook to re-run instead of
hitting the content-hash cache.

### Optional: the live in-session Stop hook beat (through Nexus)

The cheapest way to show the whole loop on Fireworks: run the hook inside a real
Claude Code session that is signed in through Nexus, instead of feeding the Stop
event by hand. No code changes; `python -m powercut doctor` must show Nexus `ok`
and `claude` on `PATH`.

```bash
DEMO=$(mktemp -d) && cd "$DEMO" && mkdir -p .claude
cp ~/code/powercut/examples/claude-code/settings.json .claude/settings.json
# powercut must be importable in that shell (e.g. pip install -e ~/code/powercut)
claude   # ask it to write a small order store (orders.py with load()/save())
```

When the agent tries to finish, the Stop hook runs `powercut verify`, blocks with
the verdict, and the agent — routed through Nexus — reads the failing boundary and
fixes the store; the next stop is released as `verified`. Keep it in a throwaway
folder: the agent writes the store with its own tools, and the verdict is still
re-run from scratch by the hook.

## Beat sheet

| Time | On screen | Say (in your own voice) |
| --- | --- | --- |
| 0:00 | Terminal: `powercut scan --target tinydb --scenario shrink`, scrolled to the failing boundary | "This is a real bug in TinyDB 4.8.2, straight from the pinned PyPI wheel. It rewrites its JSON file in place, so a crash at the right write boundary leaves a complete new object followed by the stale tail of the old one. The store no longer parses, and the committed orders are gone. Six boundaries, two fail." |
| 0:15 | `powercut scan --target unsafe_json` output | "Powercut is a crash verifier for local persistence code. It traces every file syscall, discovers each persistence boundary, kills the process there, restarts it, and checks whether committed data survived. This is a process-crash model — power loss is not simulated." |
| 0:30 | Terminal: the `unsafe_json` failure block | "Here is the minimal version of that defect. Three boundaries, one fails: `open(..., 'w')` truncates the file at line 16 before anything is written. ORD-101 and ORD-102 are lost, and a fresh restart cannot read the store at all." |
| 0:45 | Stop hook output for `fixtures/unsafe_json/store.py`: `{"decision": "block", ...}` | "Now the same check runs inside the agent's loop, as a Claude Code Stop hook. When the agent tries to finish, the hook runs `powercut verify`. The unsafe store is blocked and the agent gets the verdict — boundary, source line, lost records — so it cannot stop while its code still loses data." |
| 1:02 | Stop hook output for `fixtures/atomic_json/store.py`: `verified` (second run silent) | "On a store that stages a temporary file, fsyncs it, renames it over the old one and fsyncs the directory, the hook releases with verified. A second stop is served from the content-hash cache. The repair agent itself runs in oneshot mode with all tools disabled and never sees the held-out scenario, so it cannot weaken the verifier." |
| 1:14 | `scripts/foreign_demo.sh`: fresh temp folder, `.claude/settings.json` added, hook blocks `orders.py` with line 15 and lost ORD-101/102, then releases the fixed store | "And it is not tied to this repository. A fresh folder, one settings file, and the Stop hook runs on an ordinary order store: it blocks with the failing boundary and the lost records, then releases once the store is fixed. Twenty seconds to add it to someone else's project." |
| 1:18 | `powercut routes` output, or the benchmark view | "The honest results: across 44 Nexus generations, 40 were usable, and 2 of 40 — 5 percent, with a wide 95 percent interval of 1.4 to 16.5 — passed their round-trip tests and still lost committed data under a crash. In the paired repair experiment there was no difference: the baseline arm repaired 1 of 1, the Powercut-assisted arm repaired 2 of 2. The value is the counterexample and the gate, not a faster fix. The repair loop itself was fast when it worked: from failing boundary to a verified fix in about 21 to 23 seconds, two iterations on one run and one on the other." |
| 1:40 | `powercut routes` table | "Every agent call goes through Fireworks Nexus: Claude Code with the model alias `auto`. Nexus Auto chose the backend per request, and `powercut routes` replays the recorded event streams to show which Fireworks model actually served each message. `deepseek-v4p1-flash-1017-ultrafast` carried 62.2 percent of messages, `glm-5p3` 32.8 percent, and `deepseek-v4p1-flash-1214-ultrafast` 5.0 percent — so about two thirds of all messages were served by Fireworks' ultrafast DeepSeek models — 82 calls, $12.86 total. That observable routing is my favourite Nexus feature. Powercut: crash the code before your users do." |

## What must be said out loud

- The fault model is a **process crash**, and power loss is **not** simulated.
- The repair agent cannot weaken the verifier: in the default mode it has **no tools**
  and can only return text; the held-out contract is never shown to it.
- Nexus Auto chose the backend model; we report the alias, the served-model ids the
  gateway returned per message (`powercut routes`), and the measured cost, and we do
  not claim to know why a model was selected.
- The "two thirds ultrafast" figure is **67.2% of all 259 recorded messages**
  (62.2% + 5.0%) across every call, benchmark included. The six repair calls
  themselves were served mostly by `glm-5p3` (4 of 6), so do not say the repair
  loop ran on ultrafast.
- The repair timing is **21.06 s (one iteration)** and **23.04 s (two iterations)**
  end to end — agent inference plus public and held-out verification, from
  `repair/summary.json`. It is about 20 seconds, not 10.
- Favourite Nexus feature, in one sentence: **`powercut routes`** — Nexus Auto's
  routing is observable per message, so the same evidence bundle shows which Fireworks
  model served each turn, what it cost, and how much of the work each model carried.

## Required in the submission

- [ ] Public repository, working install, `README.md` quick start.
- [ ] Demo video with the beats above, recorded in your own voice.
- [ ] Nexus usage shown honestly (CLI + reported telemetry artifacts).
- [ ] Statement of the favourite Nexus feature (per the official video guide).
- [ ] Built during the competition with a coding agent connected through Nexus.
