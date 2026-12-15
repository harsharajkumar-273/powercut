#!/usr/bin/env bash
# The 90-second demo, as a repeatable command instead of a rehearsal.
#
#   scripts/demo.sh            # full run, including a live agent repair
#   scripts/demo.sh --no-agent # skip the inference step (cheap rehearsal)
#
# Every line printed here comes from a real campaign on this machine.
set -euo pipefail

cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
AGENT=1
[[ "${1:-}" == "--no-agent" ]] && AGENT=0

say() { printf '\n\033[1m▌ %s\033[0m\n' "$1"; }
latest_run() { # $1 target name
  "$PY" -m powercut runs --json --limit 12 \
    | "$PY" -c "import json,sys;rows=json.load(sys.stdin);print(next(r['run_id'] for r in rows if r['target']=='$1'))"
}

say "1/7  environment"
"$PY" -m powercut doctor | sed -n '1,9p'

say "2/7  the application's own test suite — every test passes"
"$PY" -m pytest examples/order_desk -q 2>&1 | tail -3

say "3/7  now interrupt one save"
"$PY" -m powercut scan --target order_desk --scenario orders
FAILING=$(latest_run order_desk)

say "4/7  the same test on a correct implementation (staging file + rename)"
"$PY" -m powercut scan --target atomic_json --scenario orders

if [[ $AGENT -eq 1 ]]; then
  say "5/7  the Nexus-connected agent receives the counterexample"
  "$PY" -m powercut repair "$FAILING" --iterations 2 --max-usd 1.00
else
  say "5/7  (skipped: --no-agent)"
fi

say "6/7  a real library: TinyDB 4.8.2 rewrites its JSON file in place"
"$PY" -m powercut scan --target tinydb --scenario shrink

say "6b/7 Python's own stdlib: shelve over dbm.dumb"
"$PY" -m powercut scan --target dbm_dumb --scenario orders

say "7/7  the paired study, if one has been run"
"$PY" -c "
import json, pathlib
bench = sorted(pathlib.Path('.powercut').glob('bench-*'), reverse=True)
for directory in bench[:1]:
    results = directory / 'results.json'
    if not results.exists():
        continue
    payload = json.loads(results.read_text())
    summary = payload.get('summary') or {}
    rate = summary.get('crash_unsafe') or {}
    print(f\"  {payload.get('run_id')}: {payload.get('status')}\")
    print(f\"  usable generations {rate.get('n')} · crash-unsafe {rate.get('k')} \"
          f\"({rate.get('rate')}) · 95% CI {rate.get('wilson95')}\")
    for arm, block in (summary.get('arms') or {}).items():
        print(f\"  {arm:<10} n={block['n']:<3} final-pass={block['final_pass']:<3} \"
              f\"cost=\${block['cost_usd']}\")
"
say "recorded runs: $("$PY" -m powercut runs --limit 40 | wc -l | tr -d ' ') · dashboard: python -m powercut serve"
