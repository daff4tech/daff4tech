import asyncio
import json
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from ..db.database import db_session, row_to_dict
from ..orchestrator.engine import orchestrator
from ..schemas.studio import AgentConfigUpdate, ApprovalRequest, StageOutputEdit
from ..services.events import event_bus

router = APIRouter(tags=["workflow"])


def _ensure_project(project_id: str) -> None:
    with db_session() as conn:
        row = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")


@router.get("/api/projects/{project_id}/workflow")
def get_workflow(project_id: str) -> Dict[str, Any]:
    _ensure_project(project_id)
    return orchestrator.get_workflow_state(project_id)


@router.post("/api/projects/{project_id}/workflow/start")
async def start_workflow(project_id: str) -> Dict[str, Any]:
    _ensure_project(project_id)
    return await orchestrator.start_pipeline(project_id)


@router.post("/api/projects/{project_id}/workflow/pause")
def pause_workflow(project_id: str) -> Dict[str, Any]:
    _ensure_project(project_id)
    return orchestrator.pause_pipeline(project_id)


@router.post("/api/projects/{project_id}/workflow/resume")
async def resume_workflow(project_id: str) -> Dict[str, Any]:
    _ensure_project(project_id)
    return await orchestrator.start_pipeline(project_id)


@router.post("/api/projects/{project_id}/workflow/cancel")
def cancel_workflow(project_id: str) -> Dict[str, Any]:
    _ensure_project(project_id)
    return orchestrator.cancel_pipeline(project_id)


@router.post("/api/projects/{project_id}/stages/{stage_key}/run")
async def run_stage(project_id: str, stage_key: str) -> Dict[str, Any]:
    _ensure_project(project_id)
    try:
        return await orchestrator.execute_stage(project_id, stage_key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/api/projects/{project_id}/stages/{stage_key}/retry")
async def retry_stage(project_id: str, stage_key: str) -> Dict[str, Any]:
    _ensure_project(project_id)
    try:
        return await orchestrator.execute_stage(project_id, stage_key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/api/projects/{project_id}/stages/{stage_key}/retry-from")
async def retry_from_stage(project_id: str, stage_key: str, auto_start: bool = True) -> Dict[str, Any]:
    _ensure_project(project_id)
    try:
        state = orchestrator.reset_from_stage(project_id, stage_key)
        if auto_start:
            state = await orchestrator.start_pipeline(project_id)
        return state
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/projects/{project_id}/stages/{stage_key}/skip")
def skip_stage(project_id: str, stage_key: str) -> Dict[str, Any]:
    _ensure_project(project_id)
    return orchestrator.skip_stage(project_id, stage_key)


@router.post("/api/projects/{project_id}/stages/{stage_key}/approve")
def approve_stage(project_id: str, stage_key: str, body: ApprovalRequest) -> Dict[str, Any]:
    _ensure_project(project_id)
    return orchestrator.approve_or_reject_stage(project_id, stage_key, body.decision, body.comment)


@router.put("/api/projects/{project_id}/stages/{stage_key}/output")
def edit_stage_output(project_id: str, stage_key: str, body: StageOutputEdit) -> Dict[str, Any]:
    _ensure_project(project_id)
    return orchestrator.edit_stage_output(project_id, stage_key, body.output, body.comment)


@router.patch("/api/projects/{project_id}/stages/{stage_key}/config")
def update_stage_config(project_id: str, stage_key: str, body: AgentConfigUpdate) -> Dict[str, Any]:
    _ensure_project(project_id)
    with db_session() as conn:
        existing = row_to_dict(
            conn.execute(
                "SELECT * FROM agent_runs WHERE project_id = ? AND stage_key = ?",
                (project_id, stage_key),
            ).fetchone()
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Stage not found")
        new_prov = body.provider_id if body.provider_id is not None else existing["provider_id"]
        new_model = body.model_name if body.model_name is not None else existing["model_name"]
        new_sys = body.system_prompt if body.system_prompt is not None else existing["system_prompt"]
        new_params = body.params if body.params is not None else existing.get("params", {})
        conn.execute(
            """
            UPDATE agent_runs SET provider_id = ?, model_name = ?, system_prompt = ?, params_json = ?
            WHERE project_id = ? AND stage_key = ?
            """,
            (new_prov, new_model, new_sys, json.dumps(new_params), project_id, stage_key),
        )
    return orchestrator.get_workflow_state(project_id)


@router.get("/api/projects/{project_id}/events")
async def sse_events(project_id: str) -> StreamingResponse:
    _ensure_project(project_id)
    queue = event_bus.subscribe_sse(project_id)

    async def gen():
        try:
            yield f"data: {json.dumps({'type': 'connected', 'project_id': project_id})}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(msg)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe_sse(project_id, queue)

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.websocket("/ws/projects/{project_id}")
async def websocket_events(ws: WebSocket, project_id: str) -> None:
    await event_bus.connect_ws(project_id, ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        event_bus.disconnect_ws(project_id, ws)
    except Exception:
        event_bus.disconnect_ws(project_id, ws)
