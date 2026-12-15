#!/usr/bin/env python3
"""Print which Fireworks models served the recorded Nexus calls.

Thin wrapper over `powercut routes`, kept as a script so the report can be
regenerated in CI or in a doc build without going through the CLI parser.

    python scripts/routing_report.py [--json]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from powercut.agents import routing  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def main() -> int:
    result = routing.report(REPO)
    if "--json" in sys.argv[1:]:
        print(json.dumps(result, indent=1))
        return 0 if result["models"] else 1
    print(routing.table(result))
    return 0 if result["models"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
