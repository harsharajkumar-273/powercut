"""The Nexus-connected coding agent, invoked as a real subprocess.

Fireworks Nexus routes a coding harness (here: Claude Code) to Fireworks models.
Powercut never talks to a model endpoint itself and never invents routing: it
runs the harness, reads what the harness reports, and stores exactly that.

Two invocation modes exist:

``oneshot`` (default)
    All built-in tools are disabled (``--tools ""``). The agent can only return
    text, so it cannot read the contracts, edit the oracle, or touch the
    recorded evidence. This is what makes "the repair agent cannot weaken the
    verifier" an enforced property rather than a promise.

``tools``
    Read/Write/Edit/Bash are available inside an isolated workspace. Richer
    agent behaviour, weaker isolation: the harness runs on the host with the
    host's filesystem reachable in principle. Only use it in a disposable
    checkout.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

GATEWAY = "https://api.fireworks.ai/inference"
HARNESS = "claude"
DEFAULT_TIMEOUT = 900

_SECRET = re.compile(
    r"(fw_[A-Za-z0-9]{16,}"
    r"|sk-[A-Za-z0-9\-_]{16,}"
    r"|(?i:api[_-]?key|authorization|bearer)\s*[:=]\s*\S+)")

# Event streams carry absolute paths. Evidence in a public repository should not
# publish somebody's home directory, so the repo root and then the home prefix are
# replaced. Order matters: "<repo>" is what keeps the paths still readable.
_HOME = Path.home().as_posix()
_REPO = Path(__file__).resolve().parents[2].as_posix()


_PATH = re.compile(r"/(?:Users|home)/[^/\"\s]+")


def redact(text: str) -> str:
    """Keys, bearer tokens and home directories never reach an artifact."""
    text = text or ""
    if _REPO:
        text = text.replace(_REPO, "<repo>")
    text = _PATH.sub("<home>", text)
    return _SECRET.sub("[redacted]", text)


def _env() -> dict:
    return {key: os.environ[key] for key in
            ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "SHELL", "TERM")
            if key in os.environ}


def _run(command: list[str], timeout: float, stdin: str | None = None,
         cwd: str | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, input=stdin, capture_output=True, text=True,
                              timeout=timeout, env=_env(), cwd=cwd)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{Path(command[0]).name} exceeded {timeout:.0f}s") from None
    except OSError as exc:
        raise RuntimeError(f"could not run {Path(command[0]).name}: {exc}") from None


def nexus_status() -> dict:
    if not shutil.which("nexus"):
        raise RuntimeError("the Nexus CLI is not on PATH (install it, then run `nexus login`)")
    result = _run(["nexus", "status", "--json"], timeout=60)
    if result.returncode:
        raise RuntimeError("`nexus status` failed: not signed in, or the account has no access")
    try:
        payload = json.loads(result.stdout)
    except ValueError:
        raise RuntimeError("`nexus status --json` returned something unreadable") from None
    auth = payload.get("auth") or {}
    residency = payload.get("residency") or {}
    harnesses = {h.get("id"): h for h in payload.get("perHarness") or []}
    return {
        "signed_in": auth.get("signedIn") is True,
        "account": (auth.get("accountId") or "")[:22],
        "cli_version": (payload.get("environment") or {}).get("cliVersion"),
        "inference_host": residency.get("inferenceHost"),
        "key_storage": (payload.get("environment") or {}).get("secretStorage", {}).get("backend")
        if isinstance((payload.get("environment") or {}).get("secretStorage"), dict)
        else payload.get("backend"),
        "harness_installed": bool((harnesses.get(HARNESS) or {}).get("installed")),
    }


def available() -> tuple[bool, str]:
    try:
        status = nexus_status()
    except RuntimeError as exc:
        return False, str(exc)
    if not status["signed_in"]:
        return False, "Nexus is not signed in"
    if not status["harness_installed"]:
        return False, f"{HARNESS} is not installed"
    if not shutil.which(HARNESS):
        return False, f"{HARNESS} is not on PATH"
    if status["inference_host"] != "api.fireworks.ai":
        return False, f"inference host is {status['inference_host']!r}, expected api.fireworks.ai"
    return True, (f"Nexus {status['cli_version']} · {HARNESS} → "
                  f"{status['inference_host']} · key in {status['key_storage']}")


def _command(mode: str, budget: float, workspace: Path | None,
             model: str = "auto", tools: str | None = None) -> list[str]:
    command = [HARNESS, "-p", "--output-format", "stream-json", "--verbose",
               "--model", model, "--strict-mcp-config",
               "--no-session-persistence", f"--max-budget-usd={budget:.2f}"]
    if mode == "oneshot":
        command += ["--tools", ""]
    elif mode == "tools":
        command += ["--tools", tools or "Read,Write,Edit,Bash,Glob,Grep",
                    "--permission-mode", "acceptEdits"]
        if workspace:
            command += ["--add-dir", str(workspace)]
    else:
        raise ValueError(f"unknown agent mode {mode!r}")
    return command


def _collect(stream: str) -> tuple[str, dict]:
    """Read the harness event stream. Only reported fields become telemetry."""
    text_parts: list[str] = []
    telemetry: dict = {"turns": 0, "model_reported": None, "tools": None,
                       "mcp_servers": None, "cost_usd": None, "input_tokens": None,
                       "output_tokens": None, "cache_read_tokens": None,
                       "duration_api_ms": None, "model_usage": None, "steps": [],
                       "models_observed": {}}
    for line in stream.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            telemetry["model_reported"] = event.get("model")
            telemetry["tools"] = event.get("tools") or []
            telemetry["mcp_servers"] = event.get("mcp_servers") or []
        elif kind == "assistant":
            message = event.get("message") or {}
            # Nexus Auto picks the backend model per request; the gateway names it on
            # every assistant message, so routing is observable even though only the
            # "auto" alias can be requested. Attribution only -- never inferred.
            served = message.get("model")
            if served:
                usage = message.get("usage") or {}
                row = telemetry["models_observed"].setdefault(
                    served, {"messages": 0, "input_tokens": 0, "output_tokens": 0})
                row["messages"] += 1
                row["input_tokens"] += usage.get("input_tokens") or 0
                row["output_tokens"] += usage.get("output_tokens") or 0
            for block in message.get("content") or []:
                if block.get("type") == "text" and block.get("text"):
                    text_parts.append(block["text"])
                elif block.get("type") == "tool_use":
                    telemetry["steps"].append({"tool": block.get("name")})
        elif kind == "result":
            usage = event.get("usage") or {}
            telemetry.update({
                "turns": event.get("num_turns"),
                "cost_usd": event.get("total_cost_usd"),
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "cache_read_tokens": usage.get("cache_read_input_tokens"),
                "duration_api_ms": event.get("duration_api_ms"),
                "model_usage": event.get("modelUsage"),
                "is_error": event.get("is_error"),
                "stop_reason": event.get("stop_reason"),
            })
            if event.get("result") and not text_parts:
                text_parts.append(str(event["result"]))
    return "\n".join(text_parts).strip(), telemetry


_CODE = re.compile(r"```(?:python|py)?\n(.*?)```", re.S)


def extract_source(text: str) -> str:
    """Pull complete Python source out of a model reply."""
    blocks = [block for block in _CODE.findall(text) if "def save" in block]
    if blocks:
        return max(blocks, key=len).strip() + "\n"
    if "def save" in text:
        start = text.find("\n")
        body = text if not text.lstrip().startswith(("Here", "The", "This", "Sure")) else text[start:]
        return body.strip() + "\n"
    raise ValueError("the reply contained no Python source defining save()")


def ask(prompt: str, *, workspace: Path | None = None, mode: str = "oneshot",
        budget: float = 0.60, timeout: float = DEFAULT_TIMEOUT,
        system: str | None = None, evidence: Path | None = None,
        model: str = "auto", tools: str | None = None) -> dict:
    """One agent call through Nexus. Returns text plus reported telemetry."""
    if mode not in ("oneshot", "tools"):
        raise ValueError(f"unknown mode {mode!r}")
    status = nexus_status()
    if not status["signed_in"]:
        raise RuntimeError("Nexus is not signed in (run `nexus login`)")
    command = _command(mode, budget, workspace, model, tools)
    if system:
        command += ["--append-system-prompt", system]
    started = time.perf_counter()
    result = _run(command, timeout=timeout, stdin=prompt,
                  cwd=str(workspace) if workspace else None)
    wall = round(time.perf_counter() - started, 2)
    text, telemetry = _collect(result.stdout)
    if result.returncode and not text:
        raise RuntimeError(redact(f"{HARNESS} exited {result.returncode}: "
                                  f"{(result.stderr or '').strip()[-400:]}"))
    telemetry.update({
        "agent": "Claude Code",
        "mode": mode,
        "requested_model": model,
        "gateway": status.get("inference_host") or GATEWAY,
        "nexus_cli": status.get("cli_version"),
        "wall_s": wall,
        "exit_code": result.returncode,
        "routing_note": ("Nexus Auto chose the backend model per request. The alias is "
                         "\"auto\"; models_observed records the model id the gateway reports "
                         "on each assistant message. No routing rationale is inferable."
                         if model == "auto" else
                         "A specific model was requested from the Nexus catalog; the "
                         "reported alias and usage are what the harness observed."),
        "prompt_sha256": _sha(prompt),
        "text_sha256": _sha(text),
        "reply_chars": len(text),
    })
    if evidence is not None:
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(redact(result.stdout), encoding="utf-8")
        telemetry["events_artifact"] = evidence.name
    return {"text": text, "telemetry": telemetry}


def _sha(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode()).hexdigest()
