# Example: the order desk

A tiny application with an ordinary persistence layer and an ordinary test suite.

```bash
python -m pytest examples/order_desk -q          # 6 passed
python -m powercut scan --target order_desk      # FAIL: 2 committed orders lost
```

The tests cover placement, restart, status changes, cancellation, Unicode IDs, and
input validation. All of it passes. What they cannot cover is the moment between
`open(..., "w")` — which truncates the live file — and the completed write, and
that is the window Powercut interrupts.

This is the demonstration in one command: nothing here is contrived to be wrong in
an obvious way. It is the shape of store a coding agent writes when nothing in the
task tells it that a crash is possible.
