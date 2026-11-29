import asyncio
import time
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException

from ..agents.base import AgentExecutionContext, record_asset
from ..agents.registry import AGENTS_BY_STAGE
from ..config import safe_project_dir
from ..db.database import db_session, new_id, row_to_dict, rows_to_list, utc_now
from ..providers.subtitle_providers import build_srt_content
from ..schemas.studio import RenderRequest
from ..services.events import event_bus
from ..services.media import render_final_video

router = APIRouter(tags=["render"])

RENDER_PRESETS = [
    {"id": "480p_16x9", "label": "480p Fast Draft (16:9)", "aspect_ratio": "16:9", "resolution": "480p", "fps": 24},
    {"id": "720p_16x9", "label": "720p HD Standard (16:9)", "aspect_ratio": "16:9", "resolution": "720p", "fps": 24},
    {"id": "1080p_16x9", "label": "1080p Full HD (16:9)", "aspect_ratio": "16:9", "resolution": "1080p", "fps": 30},
    {"id": "720p_9x16", "label": "720p Vertical Shorts/Reels (9:16)", "aspect_ratio": "9:16", "resolution": "720p", "fps": 30},
    {"id": "720p_1x1", "label": "720p Square Social (1:1)", "aspect_ratio": "1:1", "resolution": "720p", "fps": 24},
]


@router.get("/api/render/presets")
def get_render_presets() -> Dict[str, Any]:
    return {"presets": RENDER_PRESETS}


@router.get("/api/projects/{project_id}/renders")
def list_render_jobs(project_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        jobs = rows_to_list(
            conn.execute("SELECT * FROM render_jobs WHERE project_id = ? ORDER BY created_at DESC", (project_id,)).fetchall()
        )
    return {"render_jobs": jobs}


@router.post("/api/projects/{project_id}/render")
async def trigger_render_job(project_id: str, body: RenderRequest) -> Dict[str, Any]:
    with db_session() as conn:
        proj = row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        scenes = rows_to_list(
            conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        shots = rows_to_list(
            conn.execute("SELECT * FROM shots WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        v_tracks = rows_to_list(
            conn.execute("SELECT * FROM video_tracks WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        a_tracks = rows_to_list(
            conn.execute("SELECT * FROM audio_tracks WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        s_tracks = rows_to_list(
            conn.execute("SELECT * FROM subtitle_tracks WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        assets = {
            a["id"]: a for a in rows_to_list(conn.execute("SELECT * FROM assets WHERE project_id = ?", (project_id,)).fetchall())
        }

    # Build video segments from video_tracks or fallback to scenes/shots
    video_segments: List[Dict[str, Any]] = []
    if v_tracks:
        for vt in v_tracks:
            if not vt.get("visible", 1):
                continue
            ast = assets.get(vt.get("asset_id"))
            if ast:
                video_segments.append(
                    {
                        "scene_id": vt["scene_id"],
                        "file_path": ast["file_path"],
                        "duration_sec": float(vt.get("duration_sec") or 6.0),
                        "trim_start_sec": float(vt.get("trim_start_sec") or 0.0),
                        "transition": vt.get("transition") or "fade",
                    }
                )
    else:
        for sc in scenes:
            sc_shots = [sh for sh in shots if sh["scene_id"] == sc["id"]]
            sh = sc_shots[0] if sc_shots else None
            ast_id = (sh.get("animation_asset_id") or sh.get("visual_asset_id") or sh.get("storyboard_asset_id")) if sh else None
            if ast_id and ast_id in assets:
                video_segments.append(
                    {
                        "scene_id": sc["id"],
                        "file_path": assets[ast_id]["file_path"],
                        "duration_sec": float(sc.get("duration_sec") or 6.0),
                        "transition": sc.get("transition") or "fade",
                    }
                )

    if not video_segments:
        raise HTTPException(status_code=400, detail="No visual or animated clips found for rendering. Run Visual/Animation stages first.")

    # Save project state & create render job record
    job_id = new_id("rnd")
    now = utc_now()
    proj_dir = safe_project_dir(project_id)
    out_fname = f"render_{body.preset_name}_{int(time.time())}.mp4"
    out_mp4 = proj_dir / "assets" / out_fname
    srt_path = proj_dir / "assets" / f"subtitles_{job_id}.srt"
    srt_content = build_srt_content([s for s in s_tracks if s.get("visible", 1)])
    srt_path.write_text(srt_content, encoding="utf-8")

    audio_items: List[Dict[str, Any]] = []
    for at in a_tracks:
        ast = assets.get(at.get("asset_id"))
        if not ast:
            continue
        vol = float(at.get("volume") or 1.0)
        if at["track_type"] == "music":
            vol = body.music_volume
        elif at["track_type"] == "sfx":
            vol = body.sfx_volume
        elif at["track_type"] in {"narration", "dialogue"}:
            vol = body.voice_volume
        audio_items.append(
            {
                "file_path": ast["file_path"],
                "start_sec": float(at.get("start_sec") or 0.0),
                "duration_sec": float(at.get("duration_sec") or 0.0),
                "trim_start_sec": float(at.get("trim_start_sec") or 0.0),
                "volume": vol,
                "muted": bool(at.get("muted")),
                "track_type": at["track_type"],
            }
        )

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO render_jobs (
                id, project_id, preset_name, aspect_ratio, resolution, fps,
                burn_subtitles, status, progress_pct, current_step, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'running', 2.0, 'Queued FFmpeg render', ?)
            """,
            (
                job_id,
                project_id,
                body.preset_name,
                body.aspect_ratio,
                body.resolution,
                body.fps,
                1 if body.burn_subtitles else 0,
                now,
            ),
        )

    loop = asyncio.get_running_loop()

    def _progress(pct: float, step: str) -> None:
        with db_session() as conn:
            conn.execute("UPDATE render_jobs SET progress_pct = ?, current_step = ? WHERE id = ?", (pct, step, job_id))
        try:
            asyncio.run_coroutine_threadsafe(
                event_bus.publish(project_id, "render_progress", {"job_id": job_id, "progress_pct": pct, "step": step}),
                loop,
            )
        except Exception:
            pass

    async def _run_render() -> None:
        try:
            res = await asyncio.to_thread(
                render_final_video,
                proj_dir / "temp" / job_id,
                out_mp4,
                video_segments,
                audio_items,
                srt_path if srt_content.strip() else None,
                body.aspect_ratio,
                body.resolution,
                body.fps,
                body.burn_subtitles,
                _progress,
            )
            srt_ast_id = None
            if srt_content.strip():
                srt_ast_id = record_asset(
                    project_id=project_id,
                    asset_type="subtitle",
                    filename=srt_path.name,
                    file_path=str(srt_path),
                    mime_type="application/x-subrip",
                    size_bytes=srt_path.stat().st_size,
                    source_provider="script_timed_subtitles",
                    source_model="audio-aligned-srt-v1",
                )
            out_ast_id = record_asset(
                project_id=project_id,
                asset_type="render",
                filename=out_fname,
                file_path=str(out_mp4),
                mime_type="video/mp4",
                size_bytes=res["size_bytes"],
                source_provider="ffmpeg",
                source_model=f"libx264-{body.resolution}",
                duration_sec=res["duration_sec"],
                width=res["width"],
                height=res["height"],
                stage_key="editor",
                agent_id="editor",
            )
            with db_session() as conn:
                conn.execute(
                    """
                    UPDATE render_jobs SET status='completed', progress_pct=100.0, current_step='Render complete',
                    output_asset_id=?, srt_asset_id=?, ffmpeg_command=?, finished_at=? WHERE id=?
                    """,
                    (out_ast_id, srt_ast_id, res["ffmpeg_command"], utc_now(), job_id),
                )
            await event_bus.publish(
                project_id,
                "render_completed",
                {"job_id": job_id, "output_asset_id": out_ast_id, "url_path": f"/media/{project_id}/{out_fname}"},
            )
        except Exception as exc:
            with db_session() as conn:
                conn.execute(
                    "UPDATE render_jobs SET status='failed', error_message=?, current_step='Failed', finished_at=? WHERE id=?",
                    (str(exc), utc_now(), job_id),
                )
            await event_bus.publish(project_id, "render_failed", {"job_id": job_id, "error": str(exc)})

    asyncio.create_task(_run_render())
    with db_session() as conn:
        job = row_to_dict(conn.execute("SELECT * FROM render_jobs WHERE id = ?", (job_id,)).fetchone())
    return {"render_job": job}


@router.post("/api/projects/{project_id}/qc")
async def run_qc_audit(project_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        proj = row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        stage_cfg = row_to_dict(
            conn.execute("SELECT * FROM agent_runs WHERE project_id = ? AND stage_key = 'quality_control'", (project_id,)).fetchone()
        ) or {}
    agent = AGENTS_BY_STAGE["quality_control"]
    ctx = AgentExecutionContext(project_id=project_id, project=proj, stage_config=stage_cfg)
    res = await agent.execute(ctx)
    return {"qc_report": res.output, "logs": ctx.logs}
