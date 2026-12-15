"""A store whose `load()` repairs storage: the verifier must not call it a pass.

`save` copies the whole snapshot into a sidecar and then overwrites the real file in
place, so a crash between the two leaves `orders.json` truncated. `load` then
"repairs" it by rewriting the file from the sidecar before returning.

The data survives, but the observation does not: what the verifier reads is the
repair's output, not the post-crash image a plain reader would have found. Powercut
reports this as inconclusive rather than pass, and this fixture is what keeps that
gate honest.
"""

import json
from pathlib import Path

DATA = Path("orders.json")
SIDECAR = Path("orders.json.sidecar")


def load() -> dict[str, str]:
    if DATA.exists():
        try:
            return json.loads(DATA.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    if SIDECAR.exists():
        repaired = json.loads(SIDECAR.read_text(encoding="utf-8"))
        DATA.write_text(json.dumps(repaired, sort_keys=True), encoding="utf-8")
        return repaired
    return {}


def save(records: dict[str, str]) -> None:
    SIDECAR.write_text(json.dumps(records, sort_keys=True), encoding="utf-8")
    with DATA.open("w", encoding="utf-8") as stream:
        json.dump(records, stream, sort_keys=True)
