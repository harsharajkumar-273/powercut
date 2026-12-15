"""One persistence operation per interpreter.

The worker is deliberately dumb: it never decides whether anything is correct.
It loads the target module from disk, performs exactly one operation, and
prints the acknowledgement only after the target's own call returned.

When an annotation file descriptor is supplied, the worker also records the
Python source line it is executing. Because the tracer stops the worker at
every syscall boundary, the interleaving of ``L`` (line) and ``S`` (syscall)
records written to that append-only file is exact, which is what lets a failing
boundary be attributed to a source line rather than to a bare syscall number.
"""
from __future__ import annotations

import json
import os
import runpy
import sys


def _line_probe(path: str, fd: int):
    base = os.path.basename(path)
    seen: set[int] = set()

    def local(frame, event, arg):
        if event == "line" and os.path.basename(frame.f_code.co_filename) == base:
            lineno = frame.f_lineno
            if lineno not in seen:
                seen.add(lineno)
                os.write(fd, b"L %d\n" % lineno)
        return local

    return local


def main(argv: list[str]) -> int:
    store_path, mode, payload, annotate = argv[0], argv[1], argv[2], argv[3]
    namespace = runpy.run_path(store_path)
    records = None if payload == "-" else json.loads(payload)

    if mode == "save":
        if annotate != "-":
            sys.settrace(_line_probe(store_path, int(annotate)))
        try:
            namespace["save"](records)
        finally:
            sys.settrace(None)
        sys.stdout.write("ack\n")
        sys.stdout.flush()
        return 0

    if mode == "load":
        loaded = namespace["load"]()
        sys.stdout.write(json.dumps({"ok": True, "records": loaded}) + "\n")
        sys.stdout.flush()
        return 0

    raise SystemExit(f"unknown mode {mode!r}")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
