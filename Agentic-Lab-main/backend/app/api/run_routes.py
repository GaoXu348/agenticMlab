"""Run lifecycle routes: CRUD + control (pause/play/speed/seed)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.api.schemas import (
    CreateRunRequest,
    PatchRunRequest,
    SeedTaskRequest,
    SpeedRequest,
)
from app.engine.runs.manager import RunConflict, UnknownRun
from app.scenarios.registry import list_scenarios

router = APIRouter()


@router.get("/api/registries")
async def registries() -> dict[str, Any]:
    return {"scenarios": list_scenarios()}


@router.get("/api/runs")
async def list_runs(request: Request) -> dict[str, Any]:
    runs = await request.app.state.runs.list_summaries()
    return {"runs": runs}


@router.post("/api/runs")
async def create_run(request: Request, body: CreateRunRequest) -> Any:
    try:
        result = await request.app.state.runs.create_run(
            scenario_id=body.scenarioId,
            label=body.label,
            initial_task=body.initialTask,
        )
        return result
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@router.get("/api/runs/{run_id}")
async def get_run(request: Request, run_id: str) -> Any:
    try:
        return await request.app.state.runs.get_summary(run_id)
    except UnknownRun:
        return JSONResponse({"error": f"unknown run: {run_id}"}, status_code=404)


@router.patch("/api/runs/{run_id}")
async def patch_run(request: Request, run_id: str, body: PatchRunRequest) -> Any:
    try:
        return await request.app.state.runs.patch_label(run_id, body.label)
    except UnknownRun:
        return JSONResponse({"error": f"unknown run: {run_id}"}, status_code=404)


@router.post("/api/runs/{run_id}/stop")
async def stop_run(request: Request, run_id: str) -> Any:
    try:
        summary = await request.app.state.runs.stop(run_id)
        return {"ok": True, "status": summary["status"], "run": summary}
    except UnknownRun:
        return JSONResponse({"error": f"unknown run: {run_id}"}, status_code=404)


@router.delete("/api/runs/{run_id}")
async def delete_run(request: Request, run_id: str) -> Any:
    try:
        await request.app.state.runs.delete(run_id)
        return {"ok": True}
    except UnknownRun:
        return JSONResponse({"error": f"unknown run: {run_id}"}, status_code=404)
    except RunConflict as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.post("/api/runs/{run_id}/control/pause")
async def pause_run(request: Request, run_id: str) -> Any:
    try:
        summary = await request.app.state.runs.pause(run_id)
        return {"ok": True, "status": "paused", "run": summary}
    except UnknownRun:
        return JSONResponse({"error": f"unknown run: {run_id}"}, status_code=404)
    except RunConflict as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.post("/api/runs/{run_id}/control/play")
async def play_run(request: Request, run_id: str) -> Any:
    try:
        summary = await request.app.state.runs.play(run_id)
        return {"ok": True, "status": "running", "run": summary}
    except UnknownRun:
        return JSONResponse({"error": f"unknown run: {run_id}"}, status_code=404)
    except RunConflict as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.post("/api/runs/{run_id}/control/speed")
async def speed_run(request: Request, run_id: str, body: SpeedRequest) -> Any:
    try:
        summary = await request.app.state.runs.set_speed(run_id, body.tick_interval_ms)
        return {"ok": True, "tick_interval_ms": body.tick_interval_ms, "run": summary}
    except UnknownRun:
        return JSONResponse({"error": f"unknown run: {run_id}"}, status_code=404)
    except RunConflict as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)


@router.post("/api/runs/{run_id}/tasks")
async def seed_run_task(request: Request, run_id: str, body: SeedTaskRequest) -> Any:
    if not body.content.strip():
        return JSONResponse({"error": "content must be a non-empty string"}, status_code=400)
    try:
        seeded = await request.app.state.runs.seed_task(run_id, body.content)
        return {"ok": True, "seeded": seeded}
    except UnknownRun:
        return JSONResponse({"error": f"unknown run: {run_id}"}, status_code=404)
    except RunConflict as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
