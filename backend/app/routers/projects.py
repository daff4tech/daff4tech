import json
import time
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException

from ..agents.base import record_asset
from ..agents.registry import initialize_project_agents
from ..config import safe_project_dir
from ..db.database import db_session, new_id, row_to_dict, rows_to_list, utc_now
from ..orchestrator.engine import orchestrator
from ..providers.registry import provider_registry
from ..schemas.studio import (
    CharacterCreate,
    CharacterUpdate,
    ProjectCreate,
    ProjectUpdate,
    SceneCreate,
    SceneReorderRequest,
    SceneUpdate,
    ShotUpdate,
    StoryUpdate,
    SubtitleUpdate,
    TimelineAudioTrackUpdate,
    TimelineVideoTrackUpdate,
)
from ..services.exporter import export_project_bundle, import_project_bundle
from ..services.hardware import detect_hardware_profile
from ..services.media import get_target_dimensions

router = APIRouter(prefix="/api", tags=["projects"])


def _get_project_or_404(project_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        row = row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
    if not row:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return row


@router.get("/projects")
def list_projects() -> Dict[str, Any]:
    with db_session() as conn:
        projects = rows_to_list(conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall())
        enriched = []
        for p in projects:
            pid = p["id"]
            scene_cnt = conn.execute("SELECT COUNT(*) FROM scenes WHERE project_id = ?", (pid,)).fetchone()[0]
            asset_cnt = conn.execute("SELECT COUNT(*) FROM assets WHERE project_id = ?", (pid,)).fetchone()[0]
            runs = conn.execute("SELECT status FROM agent_runs WHERE project_id = ?", (pid,)).fetchall()
            completed = sum(1 for r in runs if r[0] in {"Completed", "Skipped"})
            failed = sum(1 for r in runs if r[0] == "Failed")
            latest_render = row_to_dict(
                conn.execute(
                    "SELECT id, status, progress_pct, output_asset_id, finished_at FROM render_jobs WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                    (pid,),
                ).fetchone()
            )
            enriched.append(
                {
                    **p,
                    "scene_count": scene_cnt,
                    "asset_count": asset_cnt,
                    "completed_stages": completed,
                    "failed_stages": failed,
                    "total_stages": len(runs) or 11,
                    "latest_render": latest_render,
                }
            )
    return {"projects": enriched}


@router.post("/projects")
def create_project(body: ProjectCreate) -> Dict[str, Any]:
    pid = new_id("proj")
    now = utc_now()
    safe_project_dir(pid)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, title, description, user_idea, animation_style, target_audience,
                mood, language, target_duration_sec, aspect_ratio, resolution, fps,
                hardware_mode, status, current_stage, require_stage_approvals, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'idle', 'creative_director', ?, ?, ?)
            """,
            (
                pid,
                body.title.strip(),
                body.description.strip(),
                body.user_idea.strip(),
                body.animation_style,
                body.target_audience,
                body.mood,
                body.language,
                body.target_duration_sec,
                body.aspect_ratio,
                body.resolution,
                body.fps,
                body.hardware_mode,
                1 if body.require_stage_approvals else 0,
                now,
                now,
            ),
        )
    initialize_project_agents(pid)
    return {"project": _get_project_or_404(pid)}


@router.get("/projects/{project_id}")
def get_project_workspace(project_id: str) -> Dict[str, Any]:
    proj = _get_project_or_404(project_id)
    workflow = orchestrator.get_workflow_state(project_id)
    with db_session() as conn:
        story = row_to_dict(
            conn.execute("SELECT * FROM stories WHERE project_id = ? ORDER BY version DESC LIMIT 1", (project_id,)).fetchone()
        )
        characters = rows_to_list(
            conn.execute("SELECT * FROM characters WHERE project_id = ? ORDER BY created_at ASC", (project_id,)).fetchall()
        )
        scenes = rows_to_list(
            conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        shots = rows_to_list(
            conn.execute("SELECT * FROM shots WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        assets = rows_to_list(
            conn.execute("SELECT * FROM assets WHERE project_id = ? ORDER BY created_at DESC", (project_id,)).fetchall()
        )
        video_tracks = rows_to_list(
            conn.execute("SELECT * FROM video_tracks WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        audio_tracks = rows_to_list(
            conn.execute("SELECT * FROM audio_tracks WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        subtitle_tracks = rows_to_list(
            conn.execute("SELECT * FROM subtitle_tracks WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        render_jobs = rows_to_list(
            conn.execute("SELECT * FROM render_jobs WHERE project_id = ? ORDER BY created_at DESC", (project_id,)).fetchall()
        )
        history = rows_to_list(
            conn.execute("SELECT * FROM generation_history WHERE project_id = ? ORDER BY created_at DESC LIMIT 80", (project_id,)).fetchall()
        )
        approvals = rows_to_list(
            conn.execute("SELECT * FROM approvals WHERE project_id = ? ORDER BY created_at DESC LIMIT 50", (project_id,)).fetchall()
        )

    return {
        "project": proj,
        "story": story,
        "characters": characters,
        "scenes": scenes,
        "shots": shots,
        "assets": assets,
        "workflow": workflow,
        "timeline": {
            "video_tracks": video_tracks,
            "audio_tracks": audio_tracks,
            "subtitle_tracks": subtitle_tracks,
        },
        "render_jobs": render_jobs,
        "generation_history": history,
        "approvals": approvals,
    }


@router.patch("/projects/{project_id}")
def update_project(project_id: str, body: ProjectUpdate) -> Dict[str, Any]:
    proj = _get_project_or_404(project_id)
    updates = body.model_dump(exclude_none=True)
    if not updates:
        return {"project": proj}
    if "require_stage_approvals" in updates:
        updates["require_stage_approvals"] = 1 if updates["require_stage_approvals"] else 0
    updates["updated_at"] = utc_now()
    cols = ", ".join(f"{k} = ?" for k in updates.keys())
    vals = list(updates.values()) + [project_id]
    with db_session() as conn:
        conn.execute(f"UPDATE projects SET {cols} WHERE id = ?", vals)
    return {"project": _get_project_or_404(project_id)}


@router.delete("/projects/{project_id}")
def delete_project(project_id: str) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    with db_session() as conn:
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    return {"ok": True, "deleted": project_id}


@router.put("/projects/{project_id}/story")
def update_story(project_id: str, body: StoryUpdate) -> Dict[str, Any]:
    proj = _get_project_or_404(project_id)
    now = utc_now()
    with db_session() as conn:
        existing = row_to_dict(
            conn.execute("SELECT * FROM stories WHERE project_id = ? ORDER BY version DESC LIMIT 1", (project_id,)).fetchone()
        )
        if not existing:
            sid = new_id("story")
            conn.execute(
                """
                INSERT INTO stories (
                    id, project_id, version, title, logline, synopsis, theme, conflict,
                    act_structure_json, outline_json, full_narration, approved, created_at, updated_at
                ) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    project_id,
                    body.title or proj["title"],
                    body.logline or "",
                    body.synopsis or "",
                    body.theme or "",
                    body.conflict or "",
                    json.dumps(body.act_structure or {}),
                    json.dumps(body.outline or []),
                    body.full_narration or "",
                    1 if body.approved else 0,
                    now,
                    now,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE stories SET title=?, logline=?, synopsis=?, theme=?, conflict=?,
                act_structure_json=?, outline_json=?, full_narration=?, approved=?, updated_at=?
                WHERE id=?
                """,
                (
                    body.title if body.title is not None else existing["title"],
                    body.logline if body.logline is not None else existing["logline"],
                    body.synopsis if body.synopsis is not None else existing["synopsis"],
                    body.theme if body.theme is not None else existing["theme"],
                    body.conflict if body.conflict is not None else existing["conflict"],
                    json.dumps(body.act_structure if body.act_structure is not None else existing.get("act_structure", {})),
                    json.dumps(body.outline if body.outline is not None else existing.get("outline", [])),
                    body.full_narration if body.full_narration is not None else existing["full_narration"],
                    int(body.approved) if body.approved is not None else existing["approved"],
                    now,
                    existing["id"],
                ),
            )
        story = row_to_dict(
            conn.execute("SELECT * FROM stories WHERE project_id = ? ORDER BY version DESC LIMIT 1", (project_id,)).fetchone()
        )
    return {"story": story}


@router.post("/projects/{project_id}/characters")
def create_character(project_id: str, body: CharacterCreate) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    cid = new_id("char")
    now = utc_now()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO characters (
                id, project_id, name, role, age_desc, appearance, clothing,
                color_palette_json, facial_features, proportions, personality,
                voice_profile_json, reference_prompt, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cid,
                project_id,
                body.name.strip(),
                body.role,
                body.age_desc,
                body.appearance,
                body.clothing,
                json.dumps(body.color_palette),
                body.facial_features,
                body.proportions,
                body.personality,
                json.dumps(body.voice_profile),
                body.reference_prompt,
                now,
                now,
            ),
        )
        ch = row_to_dict(conn.execute("SELECT * FROM characters WHERE id = ?", (cid,)).fetchone())
    return {"character": ch}


@router.patch("/projects/{project_id}/characters/{char_id}")
def update_character(project_id: str, char_id: str, body: CharacterUpdate) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    with db_session() as conn:
        existing = row_to_dict(
            conn.execute("SELECT * FROM characters WHERE id = ? AND project_id = ?", (char_id, project_id)).fetchone()
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Character not found")
        updates = body.model_dump(exclude_none=True)
        if "color_palette" in updates:
            updates["color_palette_json"] = json.dumps(updates.pop("color_palette"))
        if "voice_profile" in updates:
            updates["voice_profile_json"] = json.dumps(updates.pop("voice_profile"))
        if "approved" in updates:
            updates["approved"] = 1 if updates["approved"] else 0
            if updates["approved"]:
                updates["locked"] = 1
        if "locked" in updates:
            updates["locked"] = 1 if updates["locked"] else 0
        updates["updated_at"] = utc_now()
        cols = ", ".join(f"{k} = ?" for k in updates.keys())
        conn.execute(f"UPDATE characters SET {cols} WHERE id = ?", list(updates.values()) + [char_id])
        ch = row_to_dict(conn.execute("SELECT * FROM characters WHERE id = ?", (char_id,)).fetchone())
    return {"character": ch}


@router.post("/projects/{project_id}/characters/{char_id}/generate-ref")
async def generate_character_reference(project_id: str, char_id: str, force: bool = False) -> Dict[str, Any]:
    proj = _get_project_or_404(project_id)
    with db_session() as conn:
        ch = row_to_dict(
            conn.execute("SELECT * FROM characters WHERE id = ? AND project_id = ?", (char_id, project_id)).fetchone()
        )
    if not ch:
        raise HTTPException(status_code=404, detail="Character not found")
    if (ch.get("locked") or ch.get("approved")) and ch.get("reference_asset_id") and not force:
        raise HTTPException(
            status_code=409,
            detail="Character reference is approved/locked. Unlock or pass force=true to regenerate.",
        )

    proj_dir = safe_project_dir(project_id)
    fname = f"char_{char_id}_{int(time.time())}.png"
    out_path = proj_dir / "assets" / fname
    candidates = provider_registry.ordered_candidates("image", proj["hardware_mode"])
    t0 = time.monotonic()
    img_res = None
    for pid in candidates:
        inst = provider_registry.get_instance(pid)
        cfg = provider_registry.get_provider_config(pid)
        if not inst or not cfg or not cfg.get("enabled"):
            continue
        if cfg.get("requires_api_key") and not cfg.get("has_api_key"):
            continue
        try:
            img_res = await inst.generate_image(  # type: ignore[attr-defined]
                prompt=ch.get("reference_prompt") or f"Character reference sheet for {ch['name']}",
                output_path=out_path,
                width=1024,
                height=576,
                model=cfg.get("selected_model", ""),
                base_url=cfg.get("base_url", ""),
                metadata={
                    "kind": "character_sheet",
                    "name": ch["name"],
                    "role": ch["role"],
                    "color_palette": ch.get("color_palette") or ["#1e293b", "#38bdf8", "#f59e0b"],
                    "appearance": ch.get("appearance", ""),
                    "clothing": ch.get("clothing", ""),
                    "proportions": ch.get("proportions", ""),
                    "personality": ch.get("personality", ""),
                    "voice_summary": str(ch.get("voice_profile", {}).get("tone", "Custom")),
                },
            )
            break
        except Exception:
            continue
    if img_res is None:
        raise HTTPException(status_code=500, detail="No image provider succeeded")

    dur_ms = int((time.monotonic() - t0) * 1000)
    ast_id = record_asset(
        project_id=project_id,
        asset_type="char_ref",
        filename=fname,
        file_path=str(out_path),
        mime_type="image/png",
        size_bytes=out_path.stat().st_size,
        source_provider=img_res.provider_id,
        source_model=img_res.model_name,
        prompt=ch.get("reference_prompt", ""),
        license_name=img_res.license_name,
        character_id=char_id,
        width=img_res.width,
        height=img_res.height,
        stage_key="character_designer",
        agent_id="character_designer",
        duration_ms=dur_ms,
    )
    with db_session() as conn:
        conn.execute("UPDATE characters SET reference_asset_id = ?, updated_at = ? WHERE id = ?", (ast_id, utc_now(), char_id))
        updated = row_to_dict(conn.execute("SELECT * FROM characters WHERE id = ?", (char_id,)).fetchone())
    return {"character": updated, "asset_id": ast_id}


@router.post("/projects/{project_id}/scenes")
def create_scene(project_id: str, body: SceneCreate) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    sid = new_id("sc")
    with db_session() as conn:
        max_idx = conn.execute("SELECT COALESCE(MAX(order_index), -1) FROM scenes WHERE project_id = ?", (project_id,)).fetchone()[0]
        next_idx = int(max_idx) + 1
        sc_code = f"SC-{next_idx + 1:02d}"
        conn.execute(
            """
            INSERT INTO scenes (
                id, project_id, order_index, scene_code, title, location, time_of_day,
                characters_present_json, narration, dialogue_json, emotional_tone,
                visual_description, duration_sec, transition, audio_requirements_json, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Ready')
            """,
            (
                sid,
                project_id,
                next_idx,
                sc_code,
                body.title,
                body.location,
                body.time_of_day,
                json.dumps(body.characters_present),
                body.narration,
                json.dumps(body.dialogue),
                body.emotional_tone,
                body.visual_description,
                body.duration_sec,
                body.transition,
                json.dumps(body.audio_requirements),
            ),
        )
        # Create default primary shot for this scene
        sh_id = new_id("sh")
        conn.execute(
            """
            INSERT INTO shots (
                id, scene_id, project_id, order_index, shot_code, camera_angle,
                camera_movement, composition, subject, action, environment,
                duration_sec, image_prompt, animation_prompt, motion_preset, status
            ) VALUES (?, ?, ?, 0, ?, 'Eye Level', 'Slow Push In', 'Rule of Thirds', ?, ?, ?, ?, ?, 'Smooth drift', 'parallax_25d', 'Pending')
            """,
            (
                sh_id,
                sid,
                project_id,
                f"{sc_code}-SH-01",
                ", ".join(body.characters_present) or "Scene Subject",
                body.narration or body.title,
                f"{body.location} ({body.time_of_day})",
                body.duration_sec,
                body.visual_description or body.title,
            ),
        )
        sc = row_to_dict(conn.execute("SELECT * FROM scenes WHERE id = ?", (sid,)).fetchone())
        sh = row_to_dict(conn.execute("SELECT * FROM shots WHERE id = ?", (sh_id,)).fetchone())
    return {"scene": sc, "shot": sh}


@router.patch("/projects/{project_id}/scenes/{scene_id}")
def update_scene(project_id: str, scene_id: str, body: SceneUpdate) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    with db_session() as conn:
        sc = row_to_dict(
            conn.execute("SELECT * FROM scenes WHERE id = ? AND project_id = ?", (scene_id, project_id)).fetchone()
        )
        if not sc:
            raise HTTPException(status_code=404, detail="Scene not found")
        updates = body.model_dump(exclude_none=True)
        if "characters_present" in updates:
            updates["characters_present_json"] = json.dumps(updates.pop("characters_present"))
        if "dialogue" in updates:
            updates["dialogue_json"] = json.dumps(updates.pop("dialogue"))
        if "audio_requirements" in updates:
            updates["audio_requirements_json"] = json.dumps(updates.pop("audio_requirements"))
        if "approved" in updates:
            updates["approved"] = 1 if updates["approved"] else 0
        if updates:
            cols = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(f"UPDATE scenes SET {cols} WHERE id = ?", list(updates.values()) + [scene_id])
            if "duration_sec" in updates:
                conn.execute("UPDATE shots SET duration_sec = ? WHERE scene_id = ?", (updates["duration_sec"], scene_id))
                conn.execute("UPDATE video_tracks SET duration_sec = ? WHERE scene_id = ?", (updates["duration_sec"], scene_id))
        updated = row_to_dict(conn.execute("SELECT * FROM scenes WHERE id = ?", (scene_id,)).fetchone())
    return {"scene": updated}


@router.delete("/projects/{project_id}/scenes/{scene_id}")
def delete_scene(project_id: str, scene_id: str) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    with db_session() as conn:
        conn.execute("DELETE FROM scenes WHERE id = ? AND project_id = ?", (scene_id, project_id))
        conn.execute("DELETE FROM video_tracks WHERE scene_id = ? AND project_id = ?", (scene_id, project_id))
        remaining = rows_to_list(
            conn.execute("SELECT id FROM scenes WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
        for idx, r in enumerate(remaining):
            conn.execute(
                "UPDATE scenes SET order_index = ?, scene_code = ? WHERE id = ?",
                (idx, f"SC-{idx + 1:02d}", r["id"]),
            )
    return {"ok": True}


@router.post("/projects/{project_id}/scenes/reorder")
def reorder_scenes(project_id: str, body: SceneReorderRequest) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    with db_session() as conn:
        for idx, sid in enumerate(body.scene_ids):
            conn.execute(
                "UPDATE scenes SET order_index = ?, scene_code = ? WHERE id = ? AND project_id = ?",
                (idx, f"SC-{idx + 1:02d}", sid, project_id),
            )
            conn.execute(
                "UPDATE video_tracks SET order_index = ? WHERE scene_id = ? AND project_id = ?",
                (idx, sid, project_id),
            )
        scenes = rows_to_list(
            conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index ASC", (project_id,)).fetchall()
        )
    return {"scenes": scenes}


@router.patch("/projects/{project_id}/shots/{shot_id}")
def update_shot(project_id: str, shot_id: str, body: ShotUpdate) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    with db_session() as conn:
        sh = row_to_dict(conn.execute("SELECT * FROM shots WHERE id = ? AND project_id = ?", (shot_id, project_id)).fetchone())
        if not sh:
            raise HTTPException(status_code=404, detail="Shot not found")
        updates = body.model_dump(exclude_none=True)
        if "approved" in updates:
            updates["approved"] = 1 if updates["approved"] else 0
        if updates:
            cols = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(f"UPDATE shots SET {cols} WHERE id = ?", list(updates.values()) + [shot_id])
        updated = row_to_dict(conn.execute("SELECT * FROM shots WHERE id = ?", (shot_id,)).fetchone())
    return {"shot": updated}


@router.post("/projects/{project_id}/shots/{shot_id}/generate")
async def generate_single_shot_asset(project_id: str, shot_id: str, target: str = "visual") -> Dict[str, Any]:
    """Generate/regenerate storyboard, visual, or animation clip for a single shot."""
    proj = _get_project_or_404(project_id)
    with db_session() as conn:
        sh = row_to_dict(conn.execute("SELECT * FROM shots WHERE id = ? AND project_id = ?", (shot_id, project_id)).fetchone())
        if not sh:
            raise HTTPException(status_code=404, detail="Shot not found")
        sc = row_to_dict(conn.execute("SELECT * FROM scenes WHERE id = ?", (sh["scene_id"],)).fetchone()) or {}
        chars = rows_to_list(conn.execute("SELECT * FROM characters WHERE project_id = ?", (project_id,)).fetchall())

    proj_dir = safe_project_dir(project_id)
    ts = int(time.time())

    if target in {"storyboard", "visual"}:
        w, h = get_target_dimensions(proj["aspect_ratio"], "480p" if target == "storyboard" else proj["resolution"])
        fname = f"{'sb' if target == 'storyboard' else 'vis'}_{shot_id}_{ts}.png"
        out_p = proj_dir / "assets" / fname
        char_palettes = [c.get("color_palette") or ["#1e293b", "#38bdf8", "#f59e0b"] for c in chars]
        candidates = provider_registry.ordered_candidates("image", proj["hardware_mode"])
        img_res = None
        for pid in candidates:
            inst = provider_registry.get_instance(pid)
            cfg = provider_registry.get_provider_config(pid)
            if not inst or not cfg or not cfg.get("enabled"):
                continue
            if cfg.get("requires_api_key") and not cfg.get("has_api_key"):
                continue
            try:
                img_res = await inst.generate_image(  # type: ignore[attr-defined]
                    prompt=sh.get("image_prompt") or sc.get("visual_description", ""),
                    output_path=out_p,
                    width=w,
                    height=h,
                    model=cfg.get("selected_model", ""),
                    base_url=cfg.get("base_url", ""),
                    metadata={
                        "kind": "storyboard" if target == "storyboard" else "scene",
                        "shot_code": sh["shot_code"],
                        "camera_angle": sh["camera_angle"],
                        "camera_movement": sh["camera_movement"],
                        "time_of_day": sc.get("time_of_day", "Day"),
                        "emotional_tone": sc.get("emotional_tone", "warm"),
                        "characters_present": sc.get("characters_present", []),
                        "character_palettes": char_palettes,
                        "scene_label": f"{sc.get('scene_code', '')} · {sc.get('title', '')}",
                    },
                )
                break
            except Exception:
                continue
        if img_res is None:
            raise HTTPException(status_code=500, detail="Image generation failed")
        ast_id = record_asset(
            project_id=project_id,
            asset_type="storyboard" if target == "storyboard" else "image",
            filename=fname,
            file_path=str(out_p),
            mime_type="image/png",
            size_bytes=out_p.stat().st_size,
            source_provider=img_res.provider_id,
            source_model=img_res.model_name,
            prompt=sh.get("image_prompt", ""),
            license_name=img_res.license_name,
            scene_id=sh["scene_id"],
            shot_id=shot_id,
            width=img_res.width,
            height=img_res.height,
        )
        col = "storyboard_asset_id" if target == "storyboard" else "visual_asset_id"
        with db_session() as conn:
            conn.execute(f"UPDATE shots SET {col} = ? WHERE id = ?", (ast_id, shot_id))
            if target == "visual" and img_res.bg_layer_path and img_res.fg_layer_path:
                bg_id = record_asset(
                    project_id=project_id,
                    asset_type="bg_layer",
                    filename=img_res.bg_layer_path.name,
                    file_path=str(img_res.bg_layer_path),
                    mime_type="image/png",
                    size_bytes=img_res.bg_layer_path.stat().st_size,
                    source_provider=img_res.provider_id,
                    source_model=img_res.model_name,
                    scene_id=sh["scene_id"],
                    shot_id=shot_id,
                )
                fg_id = record_asset(
                    project_id=project_id,
                    asset_type="fg_layer",
                    filename=img_res.fg_layer_path.name,
                    file_path=str(img_res.fg_layer_path),
                    mime_type="image/png",
                    size_bytes=img_res.fg_layer_path.stat().st_size,
                    source_provider=img_res.provider_id,
                    source_model=img_res.model_name,
                    scene_id=sh["scene_id"],
                    shot_id=shot_id,
                )
                conn.execute("UPDATE shots SET bg_layer_asset_id=?, fg_layer_asset_id=? WHERE id=?", (bg_id, fg_id, shot_id))
        return {"ok": True, "asset_id": ast_id}

    if target == "animation":
        with db_session() as conn:
            assets = {
                a["id"]: a for a in rows_to_list(conn.execute("SELECT * FROM assets WHERE project_id = ?", (project_id,)).fetchall())
            }
        vis_id = sh.get("visual_asset_id") or sh.get("storyboard_asset_id")
        if not vis_id or vis_id not in assets:
            raise HTTPException(status_code=400, detail="Generate visual or storyboard image first")
        vis_p = Path(assets[vis_id]["file_path"])
        bg_p = Path(assets[sh["bg_layer_asset_id"]]["file_path"]) if sh.get("bg_layer_asset_id") in assets else None
        fg_p = Path(assets[sh["fg_layer_asset_id"]]["file_path"]) if sh.get("fg_layer_asset_id") in assets else None
        w, h = get_target_dimensions(proj["aspect_ratio"], proj["resolution"])
        fname = f"anim_{shot_id}_{ts}.mp4"
        out_mp4 = proj_dir / "assets" / fname
        inst = provider_registry.get_instance("ffmpeg_motion")
        vid_res = await inst.generate_video(  # type: ignore[union-attr]
            image_path=vis_p,
            output_path=out_mp4,
            duration_sec=float(sh.get("duration_sec") or 6.0),
            fps=int(proj.get("fps") or 24),
            width=w,
            height=h,
            motion_preset=sh.get("motion_preset") or "parallax_25d",
            bg_layer_path=bg_p,
            fg_layer_path=fg_p,
        )
        ast_id = record_asset(
            project_id=project_id,
            asset_type="video",
            filename=fname,
            file_path=str(out_mp4),
            mime_type="video/mp4",
            size_bytes=out_mp4.stat().st_size,
            source_provider=vid_res.provider_id,
            source_model=vid_res.model_name,
            duration_sec=vid_res.duration_sec,
            width=vid_res.width,
            height=vid_res.height,
            scene_id=sh["scene_id"],
            shot_id=shot_id,
            metadata={"motion_mode": vid_res.motion_mode, "is_generative_ai": False},
        )
        with db_session() as conn:
            conn.execute("UPDATE shots SET animation_asset_id = ?, status = 'Animated' WHERE id = ?", (ast_id, shot_id))
        return {"ok": True, "asset_id": ast_id}

    raise HTTPException(status_code=400, detail=f"Unsupported target: {target}")


@router.patch("/projects/{project_id}/timeline/video/{track_id}")
def update_video_track(project_id: str, track_id: str, body: TimelineVideoTrackUpdate) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    updates = body.model_dump(exclude_none=True)
    if "muted" in updates:
        updates["muted"] = 1 if updates["muted"] else 0
    if "visible" in updates:
        updates["visible"] = 1 if updates["visible"] else 0
    if updates:
        cols = ", ".join(f"{k} = ?" for k in updates.keys())
        with db_session() as conn:
            conn.execute(f"UPDATE video_tracks SET {cols} WHERE id = ? AND project_id = ?", list(updates.values()) + [track_id, project_id])
            row = row_to_dict(conn.execute("SELECT * FROM video_tracks WHERE id = ?", (track_id,)).fetchone())
            if row and "duration_sec" in updates:
                conn.execute("UPDATE scenes SET duration_sec = ? WHERE id = ?", (updates["duration_sec"], row["scene_id"]))
    return {"ok": True}


@router.patch("/projects/{project_id}/timeline/audio/{track_id}")
def update_audio_track(project_id: str, track_id: str, body: TimelineAudioTrackUpdate) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    updates = body.model_dump(exclude_none=True)
    if "muted" in updates:
        updates["muted"] = 1 if updates["muted"] else 0
    if "visible" in updates:
        updates["visible"] = 1 if updates["visible"] else 0
    if updates:
        cols = ", ".join(f"{k} = ?" for k in updates.keys())
        with db_session() as conn:
            conn.execute(f"UPDATE audio_tracks SET {cols} WHERE id = ? AND project_id = ?", list(updates.values()) + [track_id, project_id])
    return {"ok": True}


@router.patch("/projects/{project_id}/timeline/subtitles/{sub_id}")
def update_subtitle_track(project_id: str, sub_id: str, body: SubtitleUpdate) -> Dict[str, Any]:
    _get_project_or_404(project_id)
    updates = body.model_dump(exclude_none=True)
    if "visible" in updates:
        updates["visible"] = 1 if updates["visible"] else 0
    if updates:
        cols = ", ".join(f"{k} = ?" for k in updates.keys())
        with db_session() as conn:
            conn.execute(f"UPDATE subtitle_tracks SET {cols} WHERE id = ? AND project_id = ?", list(updates.values()) + [sub_id, project_id])
    return {"ok": True}


@router.get("/projects/{project_id}/export")
def export_project(project_id: str) -> Dict[str, Any]:
    try:
        return export_project_bundle(project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/projects/import")
def import_project(bundle: Dict[str, Any]) -> Dict[str, Any]:
    try:
        new_pid = import_project_bundle(bundle)
        initialize_project_agents(new_pid)
        return {"project": _get_project_or_404(new_pid)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
