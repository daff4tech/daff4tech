import json
from typing import Any, Dict, List

from ..db.database import db_session, new_id, row_to_dict, rows_to_list, utc_now


def export_project_bundle(project_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        project = row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
        if not project:
            raise KeyError(f"Project {project_id} not found")
        stories = rows_to_list(conn.execute("SELECT * FROM stories WHERE project_id = ?", (project_id,)).fetchall())
        characters = rows_to_list(conn.execute("SELECT * FROM characters WHERE project_id = ?", (project_id,)).fetchall())
        scenes = rows_to_list(
            conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index", (project_id,)).fetchall()
        )
        shots = rows_to_list(
            conn.execute("SELECT * FROM shots WHERE project_id = ? ORDER BY order_index", (project_id,)).fetchall()
        )
        video_tracks = rows_to_list(
            conn.execute("SELECT * FROM video_tracks WHERE project_id = ? ORDER BY order_index", (project_id,)).fetchall()
        )
        audio_tracks = rows_to_list(
            conn.execute("SELECT * FROM audio_tracks WHERE project_id = ? ORDER BY order_index", (project_id,)).fetchall()
        )
        subtitle_tracks = rows_to_list(
            conn.execute("SELECT * FROM subtitle_tracks WHERE project_id = ? ORDER BY order_index", (project_id,)).fetchall()
        )
        assets = rows_to_list(conn.execute("SELECT * FROM assets WHERE project_id = ?", (project_id,)).fetchall())

    return {
        "schema_version": "1.0",
        "exported_at": utc_now(),
        "project": project,
        "stories": stories,
        "characters": characters,
        "scenes": scenes,
        "shots": shots,
        "video_tracks": video_tracks,
        "audio_tracks": audio_tracks,
        "subtitle_tracks": subtitle_tracks,
        "assets_manifest": assets,
    }


def import_project_bundle(bundle: Dict[str, Any]) -> str:
    proj = bundle.get("project")
    if not isinstance(proj, dict) or not proj.get("title") or not proj.get("user_idea"):
        raise ValueError("Invalid project export bundle")

    now = utc_now()
    new_pid = new_id("proj")
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, title, description, user_idea, animation_style, target_audience,
                mood, language, target_duration_sec, aspect_ratio, resolution, fps,
                hardware_mode, status, current_stage, require_stage_approvals, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_pid,
                f"{proj['title']} (Imported)",
                proj.get("description", ""),
                proj["user_idea"],
                proj.get("animation_style", "2D Stylized Cinematic"),
                proj.get("target_audience", "General Audience"),
                proj.get("mood", "Adventurous & Warm"),
                proj.get("language", "en"),
                int(proj.get("target_duration_sec", 24)),
                proj.get("aspect_ratio", "16:9"),
                proj.get("resolution", "720p"),
                int(proj.get("fps", 24)),
                proj.get("hardware_mode", "local_low_resource"),
                "idle",
                "creative_director",
                int(proj.get("require_stage_approvals", 0)),
                now,
                now,
            ),
        )

        for st in bundle.get("stories", []):
            conn.execute(
                """
                INSERT INTO stories (
                    id, project_id, version, title, logline, synopsis, theme, conflict,
                    act_structure_json, outline_json, full_narration, alt_versions_json,
                    creative_brief_json, approved, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id("story"),
                    new_pid,
                    int(st.get("version", 1)),
                    st.get("title", proj["title"]),
                    st.get("logline", ""),
                    st.get("synopsis", ""),
                    st.get("theme", ""),
                    st.get("conflict", ""),
                    json.dumps(st.get("act_structure", {})),
                    json.dumps(st.get("outline", [])),
                    st.get("full_narration", ""),
                    json.dumps(st.get("alt_versions", [])),
                    json.dumps(st.get("creative_brief", {})),
                    int(st.get("approved", 0)),
                    now,
                    now,
                ),
            )

        for ch in bundle.get("characters", []):
            conn.execute(
                """
                INSERT INTO characters (
                    id, project_id, name, role, age_desc, appearance, clothing,
                    color_palette_json, facial_features, proportions, personality,
                    voice_profile_json, reference_prompt, approved, locked, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id("char"),
                    new_pid,
                    ch.get("name", "Character"),
                    ch.get("role", "Supporting"),
                    ch.get("age_desc", ""),
                    ch.get("appearance", ""),
                    ch.get("clothing", ""),
                    json.dumps(ch.get("color_palette", [])),
                    ch.get("facial_features", ""),
                    ch.get("proportions", ""),
                    ch.get("personality", ""),
                    json.dumps(ch.get("voice_profile", {})),
                    ch.get("reference_prompt", ""),
                    int(ch.get("approved", 0)),
                    int(ch.get("locked", 0)),
                    now,
                    now,
                ),
            )

        scene_id_map: Dict[str, str] = {}
        for idx, sc in enumerate(bundle.get("scenes", [])):
            new_sid = new_id("sc")
            if sc.get("id"):
                scene_id_map[sc["id"]] = new_sid
            conn.execute(
                """
                INSERT INTO scenes (
                    id, project_id, order_index, scene_code, title, location, time_of_day,
                    characters_present_json, narration, dialogue_json, emotional_tone,
                    visual_description, duration_sec, transition, audio_requirements_json,
                    status, approved, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_sid,
                    new_pid,
                    int(sc.get("order_index", idx)),
                    sc.get("scene_code", f"SC-{idx + 1:02d}"),
                    sc.get("title", f"Scene {idx + 1}"),
                    sc.get("location", ""),
                    sc.get("time_of_day", "Day"),
                    json.dumps(sc.get("characters_present", [])),
                    sc.get("narration", ""),
                    json.dumps(sc.get("dialogue", [])),
                    sc.get("emotional_tone", "warm"),
                    sc.get("visual_description", ""),
                    float(sc.get("duration_sec", 6.0)),
                    sc.get("transition", "fade"),
                    json.dumps(sc.get("audio_requirements", {})),
                    "Pending",
                    int(sc.get("approved", 0)),
                    sc.get("notes", ""),
                ),
            )

        for idx, sh in enumerate(bundle.get("shots", [])):
            mapped_scene_id = scene_id_map.get(sh.get("scene_id", ""))
            if not mapped_scene_id and scene_id_map:
                mapped_scene_id = next(iter(scene_id_map.values()))
            if not mapped_scene_id:
                continue
            conn.execute(
                """
                INSERT INTO shots (
                    id, scene_id, project_id, order_index, shot_code, camera_angle,
                    camera_movement, composition, subject, action, environment,
                    duration_sec, image_prompt, animation_prompt, motion_preset,
                    sound_requirements, status, approved
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id("sh"),
                    mapped_scene_id,
                    new_pid,
                    int(sh.get("order_index", idx)),
                    sh.get("shot_code", f"SH-{idx + 1:02d}"),
                    sh.get("camera_angle", "Eye Level"),
                    sh.get("camera_movement", "Slow Push In"),
                    sh.get("composition", "Rule of Thirds"),
                    sh.get("subject", ""),
                    sh.get("action", ""),
                    sh.get("environment", ""),
                    float(sh.get("duration_sec", 6.0)),
                    sh.get("image_prompt", ""),
                    sh.get("animation_prompt", ""),
                    sh.get("motion_preset", "parallax_25d"),
                    sh.get("sound_requirements", ""),
                    "Pending",
                    int(sh.get("approved", 0)),
                ),
            )

    return new_pid
