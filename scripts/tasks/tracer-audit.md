Review `powercut/engine/tracer.py` (plus `powercut/engine/worker.py` and
`powercut/engine/runner.py` as context) for correctness risks. This code SIGKILLs a
child process at an exact syscall boundary and must never leak a process or a file
descriptor.

Report on, with file and line references:
1. Descriptor leaks on every path, including the `finally` blocks, the `except
   Unsupported` path, and the annotation descriptor handed to the child at fd 3.
2. Whether `_terminate` can ever block forever or reap the wrong process, and what
   happens if the child is already gone.
3. The `pending` state machine in `_watch`: can a syscall entry be paired with the
   wrong exit (signal-interrupted syscalls, `PTRACE_EVENT` stops, `execve`)?
4. The stop-prefix comparison: how could a replay silently match a *shorter*
   trace than the discovery run, and would the current code notice?
5. Anything in `runner.py` that could turn a crashed attempt into an apparent pass.

Do not edit any file. You may read anything in the repository. Rank findings by
severity, and say explicitly when you find nothing wrong in a category rather than
padding the list. Reply as markdown.
