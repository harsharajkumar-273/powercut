"""Host-side execution of the crash engine inside a disposable Linux sandbox.

The engine needs Linux (ptrace + procfs + PTRACE_GET_SYSCALL_INFO). On macOS the
run therefore happens in a container that gets exactly one writable directory,
no network, no host credentials and no Docker socket. On Linux the same engine
can run locally with ``--local``.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONTAINER_ROOT = "/run"


class SandboxError(RuntimeError):
    """The sandbox could not be prepared or did not finish."""


def docker_available() -> tuple[bool, str]:
    if not shutil.which("docker"):
        return False, "docker is not on PATH"
    try:
        probe = subprocess.run(["docker", "info", "--format", "{{.OSType}}"],
                               capture_output=True, text=True, timeout=25)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"docker did not respond: {exc}"
    if probe.returncode:
        return False, "docker is installed but the daemon is not reachable"
    if probe.stdout.strip() != "linux":
        return False, f"docker daemon runs {probe.stdout.strip()} containers, need linux"
    return True, probe.stdout.strip()


def local_available() -> tuple[bool, str]:
    if platform.system() != "Linux":
        return False, f"{platform.system()} has no ptrace-based syscall tracing here"
    if not Path("/proc/self/fd").is_dir():
        return False, "procfs is not mounted"
    return True, platform.release()


def _fingerprint() -> str:
    digest = hashlib.sha256()
    for path in sorted(REPO.glob("powercut/**/*.py")):
        digest.update(str(path.relative_to(REPO)).encode())
        digest.update(path.read_bytes())
    for extra in ("Dockerfile", "requirements.txt"):
        candidate = REPO / extra
        if candidate.exists():
            digest.update(extra.encode())
            digest.update(candidate.read_bytes())
    return digest.hexdigest()[:12]


def engine_image(rebuild: bool = False, log=None) -> str:
    """Build (once per source revision) the engine image and return its tag."""
    tag = f"powercut-engine:{_fingerprint()}"
    if not rebuild:
        found = subprocess.run(["docker", "image", "inspect", tag],
                               capture_output=True, text=True)
        if found.returncode == 0:
            return tag
    if log:
        log(f"building engine image {tag} (first run only)")
    build = subprocess.run(
        ["docker", "build", "-f", str(REPO / "Dockerfile"), "-t", tag, str(REPO)],
        capture_output=True, text=True)
    if build.returncode:
        tail = (build.stderr or build.stdout).strip().splitlines()[-8:]
        raise SandboxError("docker build failed: " + " | ".join(tail))
    return tag


def image_digest(tag: str) -> str | None:
    probe = subprocess.run(["docker", "image", "inspect", tag, "--format",
                            "{{index .RepoDigests 0}}"], capture_output=True, text=True)
    return probe.stdout.strip() or None if probe.returncode == 0 else None


class Sandbox:
    """Runs one campaign. Streams engine events as JSON lines."""

    def __init__(self, mode: str = "auto", rebuild: bool = False):
        # `POWERCUT_SANDBOX` lets CI pin the path it means to exercise. On a machine
        # with Docker installed, `auto` selects the container even when the job is
        # called "engine (real crashes)" and intends native ptrace.
        mode = os.environ.get("POWERCUT_SANDBOX", mode) or mode
        if mode == "auto":
            docker_ok, detail = docker_available()
            if docker_ok:
                mode, self.detail = "docker", f"docker linux container ({detail})"
            else:
                local_ok, local_detail = local_available()
                if not local_ok:
                    raise SandboxError(
                        f"no usable sandbox: {detail}; {local_detail}. "
                        "Start Docker Desktop, or run on Linux with --sandbox local.")
                mode, self.detail = "local", f"local Linux ({local_detail})"
        elif mode == "docker":
            ok, detail = docker_available()
            if not ok:
                raise SandboxError(detail)
            self.detail = f"docker linux container ({detail})"
        elif mode == "local":
            ok, detail = local_available()
            if not ok:
                raise SandboxError(detail)
            self.detail = f"local Linux ({detail})"
        else:
            raise SandboxError(f"unknown sandbox mode {mode!r}")
        self.mode = mode
        self.image = engine_image(rebuild) if mode == "docker" else None
        self.image_digest = image_digest(self.image) if self.image else None

    def describe(self) -> dict:
        return {"mode": self.mode, "detail": self.detail, "image": self.image,
                "image_digest": self.image_digest,
                "engine_fingerprint": _fingerprint()}

    def run(self, root: Path, job: dict, on_event=None, timeout: float = 420) -> dict:
        """Execute a campaign rooted at ``root`` and return the engine report."""
        root = Path(root).resolve()
        report_path = root / "report.json"
        report_path.unlink(missing_ok=True)
        job = dict(job, root=CONTAINER_ROOT if self.mode == "docker" else str(root),
                   report_out=(f"{CONTAINER_ROOT}/report.json" if self.mode == "docker"
                               else str(report_path)))
        job_path = root / "job.json"
        job_path.write_text(json.dumps(job, indent=1), encoding="utf-8")

        if self.mode == "docker":
            command = ["docker", "run", "--rm", "--network", "none",
                       "--pids-limit", "192", "--memory", "1g",
                       "--security-opt", "no-new-privileges",
                       "-v", f"{root}:{CONTAINER_ROOT}", "-w", "/app",
                       # The image ENTRYPOINT is `python -B -m`, so only the
                       # module and its argument are passed here.
                       self.image, "powercut.engine.runner",
                       f"{CONTAINER_ROOT}/job.json"]
        else:
            env = {"PATH": os.defpath, "LC_ALL": "C.UTF-8", "PYTHONPATH": str(REPO),
                   "PYTHONDONTWRITEBYTECODE": "1"}
            command = [sys.executable, "-B", "-m", "powercut.engine.runner", str(job_path)]
            env = {**env}

        events_path = root / "events.jsonl"
        started = time.perf_counter()
        with events_path.open("w", encoding="utf-8") as events:
            process = subprocess.Popen(
                command, cwd=str(REPO) if self.mode == "local" else None,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                env=env if self.mode == "local" else None)
            try:
                for line in process.stdout:
                    line = line.strip()
                    if not line:
                        continue
                    events.write(line + "\n")
                    events.flush()
                    if on_event and line.startswith("{"):
                        try:
                            on_event(json.loads(line))
                        except ValueError:
                            pass
                process.wait(timeout=max(1.0, timeout - (time.perf_counter() - started)))
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise SandboxError(f"engine exceeded its {timeout:.0f}s budget") from None
            finally:
                if process.poll() is None:
                    process.kill()
            stderr = process.stderr.read() if process.stderr else ""

        if not report_path.exists():
            tail = " | ".join(stderr.strip().splitlines()[-6:]) or "no output"
            raise SandboxError(f"engine produced no report: {tail}")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["sandbox"] = self.describe()
        report["wall_s"] = round(time.perf_counter() - started, 3)
        # In docker mode the engine writes this file as root inside the container, so
        # rewriting it in place fails for the invoking user (EACCES) even though the
        # directory is ours. Write a sibling and rename over it: the rename only needs
        # write permission on the directory, and the result is owned by the caller.
        scratch = report_path.with_name(report_path.name + ".annotated")
        scratch.write_text(json.dumps(report, indent=1), encoding="utf-8")
        os.replace(scratch, report_path)
        return report
