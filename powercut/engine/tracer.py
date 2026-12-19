"""Trace only our disposable child, at successful Linux syscall exits.

Requires Linux >= 5.3 with procfs and ptrace permitted for children. Intended
for a single-threaded controller in a restricted container. Not a sandbox.
"""
from __future__ import annotations

import ctypes as C
import mmap
import os
import platform
import re
import resource
import signal
import struct
import tempfile
import time
from functools import cache
from pathlib import Path

# Native 64-bit ABIs only. PTRACE_GET_SYSCALL_INFO reports the audit arch.
_NAMES = (
    "openat close write pwrite writev fsync fdatasync renameat renameat2 "
    "unlinkat truncate ftruncate clone clone3 openat2 mmap pwritev pwritev2 "
    "io_uring_setup copy_file_range sendfile splice fallocate"
).split()
_TABLES = {
    0xC00000B7: dict(zip(_NAMES, (56, 57, 64, 68, 66, 82, 83, 38, 276,
                                 35, 45, 46, 220, 435, 437, 222, 70, 287,
                                 425, 285, 71, 76, 47), strict=True)),
    0xC000003E: dict(zip(_NAMES, (257, 3, 1, 18, 20, 74, 75, 264, 316,
                                 263, 76, 77, 56, 435, 437, 9, 296, 328,
                                 425, 326, 40, 275, 285), strict=True))
    | {"open": 2, "rename": 82, "unlink": 87, "fork": 57, "vfork": 58},
}
_SYSCALLS = {arch: {v: k for k, v in calls.items()} for arch, calls in _TABLES.items()}
TRACEME, PEEKDATA, SYSCALL, SETOPTIONS, GET_INFO = 0, 2, 24, 0x4200, 0x420E
TRACESYSGOOD, EXITKILL = 1, 1 << 20
MAX_EVENTS = 512


class Unsupported(Exception):
    """The workload left the documented fault model."""


@cache
def _binding():
    fn = C.CDLL(None, use_errno=True).ptrace
    fn.restype = C.c_long
    fn.argtypes = [C.c_int, C.c_int, C.c_void_p, C.c_void_p]
    return fn


def _ptrace(request, pid, addr=0, data=0):
    fn = _binding()
    C.set_errno(0)
    result = fn(request, pid, addr, data)
    if result == -1 and (err := C.get_errno()):
        raise Unsupported(f"ptrace {request:#x}: {os.strerror(err)}")
    return result


def _cstring(pid, addr):
    # Read only pathname arguments of file operations. Aligned reads avoid
    # crossing a page boundary after the terminating byte.
    path = bytearray()
    while len(path) < 4096:
        word = _ptrace(PEEKDATA, pid, addr & ~7)
        fragment = struct.pack("<q", word)[addr % 8:]
        path.extend(fragment)
        if 0 in fragment:
            return os.fsdecode(bytes(path).split(b"\0", 1)[0])
        addr += len(fragment)
    raise Unsupported("overlong pathname")


class _Files:
    def __init__(self, pid, roots, paths):
        self.pid = pid
        self.proc = f"/proc/{pid}"
        # A workdir can be reachable through more than one path: a container bind
        # mount is reported by procfs through the dentry it was mounted from. If
        # only the requested path were accepted, every file opened through the
        # other prefix would be dropped from the trace - a silent false negative.
        self.roots = tuple(dict.fromkeys(roots))
        self.initial = set(os.listdir(self.roots[0]))
        self.paths = paths
        self.aliases = {}

    def link(self, fd):
        suffix = "cwd" if C.c_int(fd).value == -100 else f"fd/{fd}"
        try:
            return os.readlink(f"{self.proc}/{suffix}")
        except FileNotFoundError:
            return ""

    def relative(self, path):
        if not os.path.isabs(path):
            return None
        resolved = Path(os.path.normpath(path))
        for root in self.roots:
            if resolved.is_relative_to(root):
                return str(resolved.relative_to(root))
        return None

    def name(self, fd, addr):
        name = _cstring(self.pid, addr)
        return self.relative(os.path.join(self.link(fd), name))

    def entry(self, op, args):
        a, b, c, d, *_ = args
        if op == "mmap":
            if (c & mmap.PROT_WRITE and d & mmap.MAP_SHARED
                    and self.relative(self.link(args[4])) is not None):
                raise Unsupported("writable shared file mapping")
            return None
        if op in ("clone", "fork", "vfork", "clone3", "openat2", "pwritev",
                  "pwritev2", "io_uring_setup", "copy_file_range",
                  "splice", "fallocate"):
            raise Unsupported(f"{op} outside supported workload")
        # sendfile(out_fd, in_fd, ...) copies into the file behind out_fd at its
        # current position, so it is a write to that file; the source fd may live
        # outside the traced root (upstream's shutil.copy stages a temp file).
        if op in ("open", "openat"):
            flags = b if op == "open" else c
            if flags & (os.O_TRUNC | os.O_CREAT):
                # Resolve from the returned fd at exit, not an assumed path.
                return {"op": "open_trunc" if flags & os.O_TRUNC else "open_create",
                        "_exclusive": bool(flags & os.O_CREAT and flags & os.O_EXCL)}
            return None
        if op in ("rename", "renameat", "renameat2"):
            src, dst = ((self.name(-100, a), self.name(-100, b)) if op == "rename"
                        else (self.name(a, b), self.name(c, d)))
            if dst is None and src is None:
                return None
            return {"op": "rename", "path": dst or "<outside>", "src": src or "<outside>",
                    "flags": args[4] if op == "renameat2" else 0}
        if op in ("unlink", "unlinkat", "truncate"):
            path = self.name(a, b) if op == "unlinkat" else self.name(-100, a)
            op = "unlink" if op == "unlinkat" else op
        else:
            # A close has already invalidated the fd at its exit stop.
            path = self.relative(self.link(a))
        if path is None:
            return None
        if op == "close":
            with open(f"{self.proc}/fdinfo/{a}") as info:
                flags = next(line.split()[1] for line in info if line.startswith("flags:"))
            if int(flags, 8) & os.O_ACCMODE == os.O_RDONLY:
                return None
        event = {"op": op, "path": path}
        if op == "pwrite":
            event["offset"] = d
        if op in ("truncate", "ftruncate"):
            event["length"] = b
        return event

    def exit(self, event, result):
        if event["op"].startswith("open_"):
            path = event["path"] = self.relative(self.link(result))
            if path is None:
                return None
            # CPython tempfile uses eight random characters before the suffix.
            # Treat this as a naming heuristic, never alias a preexisting path.
            if (event.pop("_exclusive") and "/" not in path and path not in self.initial
                    and re.search(r"[a-z0-9_]{8}(?:\.[^/]*)?$", path)):
                alias = f"<tmp:{len(self.paths) + 1}>"
                self.aliases[path] = alias
                self.paths[alias] = path
        for field in ("path", "src"):
            raw = event.get(field)
            if raw in self.aliases:
                event[field] = self.aliases[raw]
                if field == "src" or event["op"] == "unlink":
                    del self.aliases[raw]
        if event["op"] in ("write", "pwrite", "writev", "sendfile"):
            event["bytes"] = result
        event["phase"] = "exit"
        return event


def _child(argv, root, output, error, extra_fd=None):
    try:
        os.chdir(root)
        null = os.open(os.devnull, os.O_RDONLY)
        os.dup2(null, 0)
        os.dup2(output.fileno(), 1)
        os.dup2(error.fileno(), 2)
        if extra_fd is not None:
            # os.open() returns a close-on-exec descriptor, and dup2(fd, fd) is a
            # no-op that would leave the flag set. The annotation channel must
            # survive execv, so mark it inheritable explicitly.
            os.set_inheritable(extra_fd, True)
            if extra_fd != 3:
                os.dup2(extra_fd, 3, inheritable=True)
            os.set_inheritable(3, True)
        os.closerange(4 if extra_fd is not None else 3, os.sysconf("SC_OPEN_MAX"))
        for kind, cap in ((resource.RLIMIT_CPU, 3), (resource.RLIMIT_FSIZE, 8 << 20),
                          (resource.RLIMIT_AS, 512 << 20), (resource.RLIMIT_NOFILE, 64),
                          (resource.RLIMIT_CORE, 0)):
            hard = resource.getrlimit(kind)[1]
            limit = cap if hard == resource.RLIM_INFINITY else min(hard, cap)
            resource.setrlimit(kind, (limit, limit))
        _ptrace(TRACEME, 0)
        os.execvpe(argv[0], argv, {"PATH": os.defpath, "LC_ALL": "C.UTF-8",
                                   "PYTHONDONTWRITEBYTECODE": "1"})
    except BaseException as exc:
        os.write(2, f"{type(exc).__name__}: {exc}".encode()[:1000])
        os._exit(127)


def _wait(pid, deadline):
    polls = 0
    while time.monotonic() < deadline:
        found, status = os.waitpid(pid, os.WNOHANG)
        if found:
            return status
        polls += 1
        if polls > 16:
            time.sleep(0.0001)
        else:
            os.sched_yield()
    raise TimeoutError


def _terminate(pid, grace=30.0):
    """SIGKILL the tracee and reap it, but never wait forever.

    A child stuck in uninterruptible sleep (a hung device or network backing) keeps
    SIGKILL pending and `waitpid(pid, 0)` would block the campaign indefinitely. Poll
    instead, and report failure rather than hanging: an unconfirmed kill surfaces as
    an inconclusive boundary in the runner, which is honest.
    """
    # The PID is owned until reaped. Never act on a process group.
    os.kill(pid, signal.SIGKILL)
    deadline = time.monotonic() + grace
    while True:
        reaped, status = os.waitpid(pid, os.WNOHANG)
        if reaped:
            if not os.WIFSTOPPED(status):
                return os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGKILL
        elif time.monotonic() > deadline:
            return False
        else:
            time.sleep(0.01)


def _watch(pid, roots, stop, deadline, events, paths, annotate_fd=None):
    info = C.create_string_buffer(128)
    pending = None
    reaped = False
    try:
        files = _Files(pid, roots, paths)
        status = _wait(pid, deadline)
        if not os.WIFSTOPPED(status):
            reaped = True
            return "unsupported", "worker could not enter tracing mode"
        if os.WSTOPSIG(status) != signal.SIGTRAP:
            return "unsupported", "expected exec stop"
        _ptrace(SETOPTIONS, pid, 0, TRACESYSGOOD | EXITKILL)
        while True:
            _ptrace(SYSCALL, pid)
            status = _wait(pid, deadline)
            if not os.WIFSTOPPED(status):
                reaped = True
                code = os.waitstatus_to_exitcode(status)
                if code:
                    return "error", f"worker exit {code}"
                if stop is not None:
                    return "diverged", "worker exited before requested boundary"
                return "complete", ""
            if os.WSTOPSIG(status) != (signal.SIGTRAP | 0x80):
                return "unsupported", f"unexpected signal {os.WSTOPSIG(status)}"
            _ptrace(GET_INFO, pid, C.sizeof(info), C.addressof(info))
            kind, arch = struct.unpack_from("<B3xI", info)
            if arch not in _SYSCALLS:
                raise Unsupported(f"unknown architecture {arch:#x}")
            if kind == 1:
                nr, *args = struct.unpack_from("<7Q", info, 24)
                op = _SYSCALLS[arch].get(nr)
                pending = files.entry(op, args) if op else None
            elif kind == 2:
                result, failed = struct.unpack_from("<qB", info, 24)
                if failed:
                    # -ERESTARTSYS and friends: this exit belongs to no completed
                    # operation. Clearing the pair keeps the invariant local, so a
                    # future stop type that resumes without a fresh entry stop cannot
                    # pair a stale entry with someone else's exit.
                    pending = None
                    continue
                if pending is None:
                    continue
                event = files.exit(pending, result)
                if not event:
                    continue
                events.append(event)
                if annotate_fd is not None:
                    record = dict(event, index=len(events))
                    os.write(annotate_fd, b"S " + _dumps(record) + b"\n")
                if len(events) > MAX_EVENTS:
                    return "unsupported", "trace event limit exceeded"
                if stop is not None:
                    if event != stop[len(events) - 1]:
                        return "diverged", f"trace mismatch at event {len(events)}"
                    if len(events) == len(stop):
                        killed = _terminate(pid)
                        reaped = True
                        if killed:
                            return "killed", "SIGKILL confirmed"
                        return "error", "kill not confirmed"
            else:
                raise Unsupported("kernel did not report syscall phase")
    except TimeoutError:
        return "timeout", "worker exceeded deadline"
    except Unsupported as exc:
        return "unsupported", str(exc)
    finally:
        if not reaped:
            _terminate(pid)


def _dumps(value) -> bytes:
    import json

    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def dentry_roots(root: Path) -> tuple[Path, ...]:
    """Every absolute prefix under which ``root`` is observable through procfs.

    The requested path is not always the path the kernel reports: a bind mount is
    resolved through the dentry it was mounted from. A throwaway file inside the
    workdir reveals that prefix, so no file operation is lost.
    """
    roots = [root]
    probe = root / ".powercut-probe"
    try:
        fd = os.open(probe, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    except OSError:
        return tuple(roots)
    try:
        reported = os.readlink(f"/proc/self/fd/{fd}")
    except OSError:
        reported = ""
    finally:
        os.close(fd)
        try:
            probe.unlink()
        except OSError:
            pass
    if reported:
        parent = Path(os.path.normpath(reported)).parent
        if parent != root:
            roots.append(parent)
    return tuple(roots)


def trace(argv: list[str], cwd: Path, stop: list[dict] | None = None,
          timeout: float = 4, annotate: Path | None = None) -> dict:
    """Discover file events, or kill after the requested exact event prefix."""
    events: list[dict] = []
    paths: dict[str, str] = {}
    output = ""
    root = Path(cwd).resolve(strict=True)
    annotate_fd = None
    if annotate is not None:
        annotate.parent.mkdir(parents=True, exist_ok=True)
        annotate_fd = os.open(annotate, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        if platform.system() != "Linux" or not Path("/proc/self/fd").is_dir():
            status, detail = "unsupported", "requires Linux with procfs and ptrace"
        elif stop == []:
            status, detail = "diverged", "empty stop prefix"
        else:
            with tempfile.TemporaryFile() as capture, tempfile.TemporaryFile() as error:
                pid = os.fork()
                if not pid:
                    _child(argv, root, capture, error, annotate_fd)
                status, detail = _watch(pid, dentry_roots(root), stop,
                                        time.monotonic() + timeout, events, paths,
                                        annotate_fd)
                capture.seek(0)
                output = capture.read(1 << 20).decode(errors="replace")
                if status in {"error", "unsupported"}:
                    error.seek(0)
                    detail += " " + error.read(2048).decode(errors="replace").strip()
    finally:
        if annotate_fd is not None:
            os.close(annotate_fd)
    return dict(events=events, status=status, detail=detail, stdout=output, paths=paths)
