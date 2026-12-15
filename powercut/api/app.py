"""FastAPI surface for the dashboard. Reads the same artifacts the CLI writes."""
from __future__ import annotations

import json
import queue
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__, artifacts, sandbox as sandbox_module, verify
from ..agents import nexus
from ..cli import manifest, resolve_target

REPO = Path(__file__).resolve().parent.parent.parent
FRONTEND = REPO / "frontend" / "dist"
JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()

app = FastAPI(title="Powercut", version=__version__)


def _report(run_id: str) -> dict:
    try:
        directory = artifacts.find(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    report = artifacts.read(directory, "report.json")
    if report is None:
        raise HTTPException(status_code=404, detail=f"{run_id} has no report yet")
    return {"run_id": directory.name, "report": report}


@app.get("/api/health")
def health() -> dict:
    docker_ok, docker_detail = sandbox_module.docker_available()
    local_ok, local_detail = sandbox_module.local_available()
    nexus_ok, nexus_detail = nexus.available()
    return {
        "powercut": __version__,
        "sandbox": {"docker": {"ok": docker_ok, "detail": docker_detail},
                    "local": {"ok": local_ok, "detail": local_detail}},
        "nexus": {"ok": nexus_ok, "detail": nexus_detail},
        "runs": len(artifacts.index()),
        "benchmarks": len(list(artifacts.root().parent.glob("bench-*"))),
    }


@app.get("/api/targets")
def targets() -> dict:
    entries = []
    for entry in manifest():
        path = REPO / "fixtures" / entry["name"] / "store.py"
        entries.append({**entry, "path": str(path.relative_to(REPO)),
                        "source": path.read_text(encoding="utf-8")
                        if path.exists() else None})
    return {"targets": entries}


@app.get("/api/runs")
def runs(limit: int = 50, include_internal: bool = False) -> dict:
    rows = artifacts.index(limit, include_internal=include_internal)
    for row in rows:
        directory = artifacts.root() / row["run_id"]
        summary_path = directory / "repair" / "summary.json"
        row["has_repair"] = summary_path.exists()
        row["repair_verified"] = (bool(artifacts.read(directory / "repair", "summary.json",
                                                     {}).get("verified"))
                                  if summary_path.exists() else False)
    return {"runs": rows}


@app.get("/api/runs/{run_id}")
def run_detail(run_id: str) -> dict:
    payload = _report(run_id)
    report = payload["report"]
    directory = artifacts.find(run_id)
    repair = artifacts.read(directory / "repair", "summary.json") if (directory / "repair").is_dir() else None
    return {
        "run_id": payload["run_id"],
        "report": report,
        "repair": repair,
        "artifacts": sorted(str(p.relative_to(directory))
                            for p in directory.rglob("*") if p.is_file())[:120],
    }


@app.get("/api/runs/{run_id}/file")
def run_file(run_id: str, path: str) -> dict:
    directory = artifacts.find(run_id)
    target = (directory / path).resolve()
    if not str(target).startswith(str(directory.resolve())) or not target.is_file():
        raise HTTPException(status_code=404, detail="no such artifact")
    try:
        payload = {"path": path, "text": target.read_text(encoding="utf-8")[:200_000]}
    except UnicodeDecodeError:
        payload = {"path": path, "text": f"<binary {target.stat().st_size} bytes>"}
    # A repair call's agent.json predates `models_observed`, but its event stream is
    # on disk beside it, so the served-model breakdown is recomputed here instead of
    # only existing for runs recorded after that field was added. Clearly derived:
    # the artifact text itself is never rewritten.
    if target.name == "agent.json":
        events = target.with_name("agent-events.jsonl")
        if events.is_file():
            from ..agents.nexus import _collect

            _, telemetry = _collect(events.read_text(encoding="utf-8", errors="replace"))
            payload["derived"] = {
                "models_observed": telemetry.get("models_observed") or {},
                "routing_note": "recomputed from agent-events.jsonl",
            }
    return payload


@app.get("/api/benchmarks")
def benchmarks() -> dict:
    rows = []
    for directory in sorted(artifacts.root().parent.glob("bench-*"), reverse=True):
        results = directory / "results.json"
        if results.exists():
            payload = json.loads(results.read_text(encoding="utf-8"))
            rows.append({
                "run_id": directory.name,
                "status": payload.get("status"),
                "tasks": len(payload.get("rows") or []),
                "limit": payload.get("limit"),
                "turns": payload.get("turns"),
                "summary": payload.get("summary"),
                "started": (payload.get("rows") or [{}])[0].get("started_at")
                           if payload.get("rows") else None,
            })
    return {"benchmarks": rows}


@app.get("/api/benchmarks/{run_id}")
def benchmark_detail(run_id: str) -> dict:
    directory = artifacts.root().parent / run_id
    results = directory / "results.json"
    if not run_id.startswith("bench-") or not results.exists():
        raise HTTPException(status_code=404, detail="no such benchmark")
    return json.loads(results.read_text(encoding="utf-8"))


def _start(source: str, name: str, kind: str, scenario: str, options: dict) -> str:
    job_id = f"job-{int(time.time()*1000)}-{len(JOBS)}"
    events: queue.Queue = queue.Queue()
    with JOBS_LOCK:
        JOBS[job_id] = {"queue": events, "status": "running", "run_id": None,
                        "log": [], "started": time.time()}

    def emit(event: dict) -> None:
        JOBS[job_id]["log"].append(event)
        events.put(event)

    def work() -> None:
        try:
            campaign = verify.run_campaign(
                source, name=name, kind=kind, scenario=scenario,
                repeats=options.get("repeats", 2), timeout=options.get("timeout", 6.0),
                budget=options.get("budget", 420.0), on_event=emit)
            JOBS[job_id].update(status="complete", run_id=campaign.run_id)
            events.put({"event": "complete", "run_id": campaign.run_id,
                        "status": campaign.status})
        except Exception as exc:  # the UI must see why nothing appeared
            JOBS[job_id]["status"] = "failed"
            events.put({"event": "error", "detail": f"{type(exc).__name__}: {exc}"})
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()
    return job_id


@app.post("/api/scan")
async def scan(request: Request) -> JSONResponse:
    body = await request.json()
    spec = body.get("target")
    if not spec:
        raise HTTPException(status_code=400, detail="target is required")
    target = resolve_target(spec)
    job_id = _start(target.source, target.name, target.kind,
                    body.get("scenario", "orders"), body)
    return JSONResponse({"job_id": job_id, "target": target.name})


@app.post("/api/repair")
async def repair(request: Request) -> JSONResponse:
    body = await request.json()
    run_id = body.get("run_id")
    if not run_id:
        raise HTTPException(status_code=400, detail="run_id is required")
    job_id = f"repair-{int(time.time()*1000)}"
    events: queue.Queue = queue.Queue()
    with JOBS_LOCK:
        JOBS[job_id] = {"queue": events, "status": "running", "run_id": run_id,
                        "log": [], "started": time.time()}

    def work() -> None:
        from ..agents.repair import repair_run
        from types import SimpleNamespace

        args = SimpleNamespace(
            run_id=run_id, iterations=body.get("iterations", 2),
            max_usd=body.get("max_usd", 1.50), mode=body.get("mode", "oneshot"),
            sandbox="auto", repeats=2, timeout=6.0, budget=420.0, json=True)
        try:
            code = repair_run(args)
            JOBS[job_id]["status"] = "complete" if code == 0 else "failed"
            events.put({"event": "complete", "status": JOBS[job_id]["status"],
                        "repair": artifacts.read(artifacts.find(run_id) / "repair",
                                                 "summary.json")})
        except Exception as exc:
            JOBS[job_id]["status"] = "failed"
            events.put({"event": "error", "detail": f"{type(exc).__name__}: {exc}"})
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()
    return JSONResponse({"job_id": job_id})


@app.get("/api/jobs/{job_id}")
def job_state(job_id: str) -> dict:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="no such job")
    return {"job_id": job_id, "status": job["status"], "run_id": job["run_id"],
            "events": job["log"][-400:]}


@app.get("/api/events/{job_id}")
def events(job_id: str) -> StreamingResponse:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="no such job")

    def stream():
        # One cursor over the append-only log: a client that connects late gets
        # the backlog once, and nothing is delivered twice.
        seen = 0
        idle = 0.0
        while True:
            log = job["log"]
            if seen < len(log):
                for event in log[seen:]:
                    yield f"data: {json.dumps(event)}\n\n"
                seen = len(log)
                idle = 0.0
            elif job["status"] != "running":
                yield "data: {\"event\": \"closed\"}\n\n"
                return
            else:
                time.sleep(0.25)
                idle += 0.25
                if idle >= 15:
                    idle = 0.0
                    yield ": keep-alive\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                            headers={"Cache-Control": "no-cache",
                                     "X-Accel-Buffering": "no"})


if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="dashboard")
else:
    @app.get("/")
    def placeholder() -> dict:
        return {"detail": "dashboard not built: run `npm --prefix frontend install && "
                          "npm --prefix frontend run build`"}


def serve(args) -> int:
    import uvicorn

    print(f"powercut dashboard → http://{args.host}:{args.port}")
    if not FRONTEND.exists():
        print("  (frontend/dist missing: only the JSON API is served)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0
