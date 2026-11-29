import asyncio
import json
import time
from typing import Any, Dict, List, Optional, Set

from ..agents.base import AgentExecutionContext
from ..agents.registry import AGENTS_BY_STAGE, PIPELINE_AGENTS, initialize_project_agents
from ..db.database import db_session, new_id, row_to_dict, rows_to_list, utc_now
from ..services.events import event_bus


class WorkflowOrchestrator:
    def __init__(self) -> None:
        self._tasks: Dict[str, asyncio.Task] = {}
        self._flags: Dict[str, Dict[str, bool]] = {}

    def _get_flags(self, project_id: str) -> Dict[str, bool]:
        if project_id not in self._flags:
            self._flags[project_id] = {"pause": False, "cancel": False}
        return self._flags[project_id]

    def _refresh_readiness(self, project_id: str) -> List[Dict[str, Any]]:
        initialize_project_agents(project_id)
        with db_session() as conn:
            runs = rows_to_list(
                conn.execute(
                    "SELECT * FROM agent_runs WHERE project_id = ? ORDER BY stage_order ASC",
                    (project_id,),
                ).fetchall()
            )
            by_key = {r["stage_key"]: r for r in runs}
            for r in runs:
                deps = r.get("dependencies") or []
                all_done = all(by_key.get(d, {}).get("status") in {"Completed", "Skipped"} for d in deps)
                if r["status"] == "Pending" and all_done:
                    conn.execute(
                        "UPDATE agent_runs SET status = 'Ready' WHERE id = ?",
                        (r["id"],),
                    )
                    r["status"] = "Ready"
                elif r["status"] == "Ready" and not all_done:
                    conn.execute(
                        "UPDATE agent_runs SET status = 'Pending' WHERE id = ?",
                        (r["id"],),
                    )
                    r["status"] = "Pending"
        return runs

    def get_workflow_state(self, project_id: str) -> Dict[str, Any]:
        runs = self._refresh_readiness(project_id)
        with db_session() as conn:
            wf = row_to_dict(conn.execute("SELECT * FROM workflows WHERE project_id = ?", (project_id,)).fetchone())
            proj = row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
        completed = sum(1 for r in runs if r["status"] in {"Completed", "Skipped"})
        failed = sum(1 for r in runs if r["status"] == "Failed")
        running = sum(1 for r in runs if r["status"] == "Running")
        return {
            "project_id": project_id,
            "workflow_status": wf["status"] if wf else (proj["status"] if proj else "idle"),
            "active_stage": wf.get("active_stage") if wf else None,
            "progress_pct": round((completed / max(1, len(runs))) * 100.0, 1),
            "completed_count": completed,
            "failed_count": failed,
            "running_count": running,
            "total_stages": len(runs),
            "stages": runs,
        }

    def _downstream_stages(self, start_stage: str) -> Set[str]:
        affected = {start_stage}
        changed = True
        while changed:
            changed = False
            for ag in PIPELINE_AGENTS:
                if ag.stage_key not in affected and any(d in affected for d in ag.dependencies):
                    affected.add(ag.stage_key)
                    changed = True
        return affected

    async def execute_stage(self, project_id: str, stage_key: str) -> Dict[str, Any]:
        agent = AGENTS_BY_STAGE.get(stage_key)
        if not agent:
            raise KeyError(f"Unknown stage: {stage_key}")
        self._refresh_readiness(project_id)

        with db_session() as conn:
            proj = row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
            stage_cfg = row_to_dict(
                conn.execute(
                    "SELECT * FROM agent_runs WHERE project_id = ? AND stage_key = ?",
                    (project_id, stage_key),
                ).fetchone()
            )
        if not proj or not stage_cfg:
            raise KeyError(f"Project or stage not found: {project_id}/{stage_key}")

        input_snap = agent.build_input_snapshot(project_id)
        ctx = AgentExecutionContext(project_id=project_id, project=proj, stage_config=stage_cfg)
        ctx.log(f"Starting {agent.name} ({stage_key})")

        started_at = utc_now()
        t0 = time.monotonic()
        with db_session() as conn:
            conn.execute(
                """
                UPDATE agent_runs
                SET status = 'Running', input_json = ?, error_message = '', started_at = ?, logs_json = ?
                WHERE project_id = ? AND stage_key = ?
                """,
                (json.dumps(input_snap), started_at, json.dumps(ctx.logs), project_id, stage_key),
            )
            conn.execute(
                "UPDATE projects SET status = 'running', current_stage = ?, updated_at = ? WHERE id = ?",
                (stage_key, started_at, project_id),
            )
            conn.execute(
                """
                INSERT INTO workflows (id, project_id, status, active_stage, started_at, updated_at)
                VALUES (?, ?, 'running', ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET status='running', active_stage=excluded.active_stage, updated_at=excluded.updated_at
                """,
                (new_id("wf"), project_id, stage_key, started_at, started_at),
            )
        await event_bus.publish(project_id, "stage_started", {"stage_key": stage_key, "agent_name": agent.name})

        try:
            result = await agent.execute(ctx)
            dur_ms = int((time.monotonic() - t0) * 1000)
            req_approval = bool(proj.get("require_stage_approvals")) and stage_key in {
                "story_writer",
                "script_breakdown",
                "character_designer",
                "storyboard_artist",
            }
            final_status = "Requires Approval" if req_approval else "Completed"
            finished_at = utc_now()

            with db_session() as conn:
                conn.execute(
                    """
                    UPDATE agent_runs
                    SET status = ?, output_json = ?, provider_id = ?, model_name = ?,
                        tokens_used = ?, duration_ms = ?, resource_notes = ?, logs_json = ?, finished_at = ?
                    WHERE project_id = ? AND stage_key = ?
                    """,
                    (
                        final_status,
                        json.dumps(result.output),
                        result.provider_id,
                        result.model_name,
                        result.tokens_used,
                        dur_ms,
                        result.resource_notes,
                        json.dumps(ctx.logs),
                        finished_at,
                        project_id,
                        stage_key,
                    ),
                )
            self._refresh_readiness(project_id)
            await event_bus.publish(
                project_id,
                "stage_completed",
                {
                    "stage_key": stage_key,
                    "status": final_status,
                    "provider_id": result.provider_id,
                    "model_name": result.model_name,
                    "duration_ms": dur_ms,
                },
            )
            return self.get_workflow_state(project_id)

        except Exception as exc:
            dur_ms = int((time.monotonic() - t0) * 1000)
            err = str(exc)
            ctx.log(f"ERROR: {err}")
            finished_at = utc_now()
            with db_session() as conn:
                conn.execute(
                    """
                    UPDATE agent_runs
                    SET status = 'Failed', error_message = ?, logs_json = ?, duration_ms = ?,
                        retry_count = retry_count + 1, finished_at = ?
                    WHERE project_id = ? AND stage_key = ?
                    """,
                    (err, json.dumps(ctx.logs), dur_ms, finished_at, project_id, stage_key),
                )
                conn.execute(
                    "UPDATE projects SET status = 'error', updated_at = ? WHERE id = ?",
                    (finished_at, project_id),
                )
            await event_bus.publish(project_id, "stage_failed", {"stage_key": stage_key, "error": err})
            raise

    async def start_pipeline(self, project_id: str) -> Dict[str, Any]:
        existing = self._tasks.get(project_id)
        if existing and not existing.done():
            return self.get_workflow_state(project_id)

        flags = self._get_flags(project_id)
        flags["pause"] = False
        flags["cancel"] = False
        self._refresh_readiness(project_id)

        async def _runner() -> None:
            try:
                while True:
                    if flags["cancel"]:
                        with db_session() as conn:
                            conn.execute("UPDATE projects SET status = 'cancelled', updated_at = ? WHERE id = ?", (utc_now(), project_id))
                            conn.execute("UPDATE workflows SET status = 'cancelled', updated_at = ? WHERE project_id = ?", (utc_now(), project_id))
                        await event_bus.publish(project_id, "workflow_cancelled", {})
                        break

                    if flags["pause"]:
                        with db_session() as conn:
                            conn.execute("UPDATE projects SET status = 'paused', updated_at = ? WHERE id = ?", (utc_now(), project_id))
                            conn.execute("UPDATE workflows SET status = 'paused', updated_at = ? WHERE project_id = ?", (utc_now(), project_id))
                        await event_bus.publish(project_id, "workflow_paused", {})
                        break

                    state = self.get_workflow_state(project_id)
                    stages = state["stages"]

                    if any(s["status"] == "Failed" for s in stages):
                        with db_session() as conn:
                            conn.execute("UPDATE workflows SET status = 'failed', updated_at = ? WHERE project_id = ?", (utc_now(), project_id))
                        break

                    if any(s["status"] == "Requires Approval" for s in stages):
                        with db_session() as conn:
                            conn.execute("UPDATE projects SET status = 'waiting_approval', updated_at = ? WHERE id = ?", (utc_now(), project_id))
                            conn.execute("UPDATE workflows SET status = 'waiting_approval', updated_at = ? WHERE project_id = ?", (utc_now(), project_id))
                        await event_bus.publish(project_id, "workflow_waiting_approval", {})
                        break

                    ready = [s for s in stages if s["status"] == "Ready"]
                    if not ready:
                        all_done = all(s["status"] in {"Completed", "Skipped"} for s in stages)
                        final_st = "completed" if all_done else "idle"
                        with db_session() as conn:
                            conn.execute("UPDATE projects SET status = ?, updated_at = ? WHERE id = ?", (final_st, utc_now(), project_id))
                            conn.execute("UPDATE workflows SET status = ?, active_stage = NULL, updated_at = ? WHERE project_id = ?", (final_st, utc_now(), project_id))
                        await event_bus.publish(project_id, "workflow_completed", {"status": final_st})
                        break

                    with db_session() as conn:
                        proj = row_to_dict(conn.execute("SELECT hardware_mode FROM projects WHERE id = ?", (project_id,)).fetchone())
                    hw_mode = proj["hardware_mode"] if proj else "local_low_resource"
                    max_conc = 1 if hw_mode == "local_low_resource" else (2 if hw_mode == "local_gpu" else 3)
                    batch = ready[:max_conc]
                    await asyncio.gather(*(self.execute_stage(project_id, s["stage_key"]) for s in batch), return_exceptions=True)

            except Exception as exc:
                await event_bus.publish(project_id, "workflow_error", {"error": str(exc)})

        self._tasks[project_id] = asyncio.create_task(_runner())
        return self.get_workflow_state(project_id)

    async def run_pipeline_blocking(self, project_id: str) -> Dict[str, Any]:
        """Useful for tests and synchronous CLI runs."""
        await self.start_pipeline(project_id)
        task = self._tasks.get(project_id)
        if task:
            await task
        return self.get_workflow_state(project_id)

    def pause_pipeline(self, project_id: str) -> Dict[str, Any]:
        self._get_flags(project_id)["pause"] = True
        with db_session() as conn:
            conn.execute("UPDATE projects SET status = 'paused', updated_at = ? WHERE id = ?", (utc_now(), project_id))
        return self.get_workflow_state(project_id)

    def cancel_pipeline(self, project_id: str) -> Dict[str, Any]:
        self._get_flags(project_id)["cancel"] = True
        with db_session() as conn:
            conn.execute("UPDATE projects SET status = 'cancelled', updated_at = ? WHERE id = ?", (utc_now(), project_id))
        return self.get_workflow_state(project_id)

    def reset_from_stage(self, project_id: str, stage_key: str) -> Dict[str, Any]:
        if stage_key not in AGENTS_BY_STAGE:
            raise KeyError(f"Unknown stage: {stage_key}")
        affected = self._downstream_stages(stage_key)
        with db_session() as conn:
            for sk in affected:
                conn.execute(
                    """
                    UPDATE agent_runs
                    SET status = 'Pending', error_message = '', output_json = '{}'
                    WHERE project_id = ? AND stage_key = ?
                    """,
                    (project_id, sk),
                )
            conn.execute("UPDATE projects SET status = 'idle', updated_at = ? WHERE id = ?", (utc_now(), project_id))
        return self.get_workflow_state(project_id)

    def skip_stage(self, project_id: str, stage_key: str) -> Dict[str, Any]:
        with db_session() as conn:
            conn.execute(
                "UPDATE agent_runs SET status = 'Skipped', finished_at = ? WHERE project_id = ? AND stage_key = ?",
                (utc_now(), project_id, stage_key),
            )
        return self.get_workflow_state(project_id)

    def approve_or_reject_stage(self, project_id: str, stage_key: str, decision: str, comment: str = "") -> Dict[str, Any]:
        new_status = "Completed" if decision == "approved" else "Ready"
        with db_session() as conn:
            conn.execute(
                "UPDATE agent_runs SET status = ? WHERE project_id = ? AND stage_key = ?",
                (new_status, project_id, stage_key),
            )
            conn.execute(
                """
                INSERT INTO approvals (id, project_id, target_type, target_id, decision, comment, created_at)
                VALUES (?, ?, 'stage', ?, ?, ?, ?)
                """,
                (new_id("apr"), project_id, stage_key, decision, comment, utc_now()),
            )
        return self.get_workflow_state(project_id)

    def edit_stage_output(self, project_id: str, stage_key: str, output: Dict[str, Any], comment: str = "") -> Dict[str, Any]:
        with db_session() as conn:
            conn.execute(
                "UPDATE agent_runs SET output_json = ?, status = 'Completed' WHERE project_id = ? AND stage_key = ?",
                (json.dumps(output), project_id, stage_key),
            )
            conn.execute(
                """
                INSERT INTO approvals (id, project_id, target_type, target_id, decision, comment, created_at)
                VALUES (?, ?, 'stage_edit', ?, 'edited', ?, ?)
                """,
                (new_id("apr"), project_id, stage_key, comment, utc_now()),
            )
        return self.get_workflow_state(project_id)


orchestrator = WorkflowOrchestrator()
