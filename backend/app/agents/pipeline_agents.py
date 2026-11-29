import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..config import safe_project_dir
from ..db.database import db_session, new_id, row_to_dict, rows_to_list, utc_now
from ..providers.base import TextGenerationResult
from ..providers.registry import provider_registry
from ..providers.subtitle_providers import build_srt_content, build_vtt_content
from ..services.media import get_target_dimensions, probe_media, render_final_video
from .base import AgentExecutionContext, AgentResult, BaseStudioAgent, record_asset


async def _run_text_with_routing(
    ctx: AgentExecutionContext,
    system_prompt: str,
    user_prompt: str,
    context_data: Dict[str, Any],
    temperature: float = 0.7,
) -> Tuple[Dict[str, Any], TextGenerationResult]:
    hw_mode = ctx.project.get("hardware_mode", "local_low_resource")
    preferred = ctx.stage_config.get("provider_id") or None
    preferred_model = ctx.stage_config.get("model_name") or ""
    candidates = provider_registry.ordered_candidates("text", hw_mode, preferred)
    last_err = None

    for pid in candidates:
        inst = provider_registry.get_instance(pid)
        cfg = provider_registry.get_provider_config(pid)
        if not inst or not cfg or not cfg.get("enabled"):
            continue
        if cfg.get("requires_api_key") and not cfg.get("has_api_key"):
            continue
        model_to_use = preferred_model if pid == preferred and preferred_model else cfg.get("selected_model", "")
        try:
            ctx.log(f"Trying text provider '{pid}' (model: {model_to_use or 'default'})")
            res = await inst.generate_text(  # type: ignore[attr-defined]
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                model=model_to_use,
                base_url=cfg.get("base_url", ""),
                json_mode=True,
                temperature=temperature,
                context=context_data,
            )
            if res.raw_json:
                return res.raw_json, res
            # Attempt parse fallback if LLM didn't honor raw JSON cleanly
            raise ValueError(f"Provider {pid} returned non-JSON text")
        except Exception as exc:
            last_err = str(exc)
            ctx.log(f"Provider '{pid}' failed: {last_err}")
            # If user explicitly forced a non-fallback provider and disabled auto-fallback, respect it?
            # We still fall back to next enabled candidate so zero-cost studio remains resilient, while logging transparently!
            continue

    raise RuntimeError(f"All text providers failed: {last_err}")


async def _run_image_with_routing(
    ctx: AgentExecutionContext,
    prompt: str,
    output_path: Path,
    width: int,
    height: int,
    style: str = "",
    metadata: Optional[Dict[str, Any]] = None,
):
    hw_mode = ctx.project.get("hardware_mode", "local_low_resource")
    preferred = ctx.stage_config.get("provider_id") or None
    preferred_model = ctx.stage_config.get("model_name") or ""
    candidates = provider_registry.ordered_candidates("image", hw_mode, preferred)
    last_err = None

    for pid in candidates:
        inst = provider_registry.get_instance(pid)
        cfg = provider_registry.get_provider_config(pid)
        if not inst or not cfg or not cfg.get("enabled"):
            continue
        if cfg.get("requires_api_key") and not cfg.get("has_api_key"):
            continue
        model_to_use = preferred_model if pid == preferred and preferred_model else cfg.get("selected_model", "")
        try:
            ctx.log(f"Generating image via '{pid}' ({width}x{height})")
            return await inst.generate_image(  # type: ignore[attr-defined]
                prompt=prompt,
                output_path=output_path,
                width=width,
                height=height,
                model=model_to_use,
                base_url=cfg.get("base_url", ""),
                style=style,
                metadata=metadata,
            )
        except Exception as exc:
            last_err = str(exc)
            ctx.log(f"Image provider '{pid}' failed: {last_err}")
            continue
    raise RuntimeError(f"All image providers failed: {last_err}")


# ---------------------------------------------------------------------------
# AGENT 1: CREATIVE DIRECTOR
# ---------------------------------------------------------------------------
class CreativeDirectorAgent(BaseStudioAgent):
    agent_id = "creative_director"
    name = "Creative Director"
    role = "Interprets user idea, sets visual style, audience, mood, pacing, and coordinates pipeline."
    stage_key = "creative_director"
    stage_order = 1
    category = "text"
    dependencies: List[str] = []
    default_system_prompt = (
        "You are an animation Creative Director. Interpret the user's idea and output JSON with key "
        "'creative_brief' containing project_title, interpreted_premise, target_audience, recommended_style, "
        "mood_and_tone, color_script (hex list), recommended_scene_count, target_duration_sec, pipeline_strategy (list), director_notes."
    )
    default_params = {"temperature": 0.65}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        sys_p = ctx.stage_config.get("system_prompt") or self.default_system_prompt
        user_p = (
            f"Title: {p['title']}\nIdea: {p['user_idea']}\nStyle: {p['animation_style']}\n"
            f"Audience: {p['target_audience']}\nMood: {p['mood']}\n"
            f"Target Duration: {p['target_duration_sec']}s\nLanguage: {p['language']}\nReturn valid JSON only."
        )
        data, res = await _run_text_with_routing(
            ctx,
            sys_p,
            user_p,
            {
                "task": "creative_director",
                "title": p["title"],
                "user_idea": p["user_idea"],
                "animation_style": p["animation_style"],
                "target_audience": p["target_audience"],
                "mood": p["mood"],
                "target_duration_sec": p["target_duration_sec"],
                "language": p["language"],
            },
            temperature=float(ctx.stage_config.get("params", {}).get("temperature", 0.65)),
        )
        brief = data.get("creative_brief", data)
        # Ensure story draft placeholder carries brief
        with db_session() as conn:
            existing = conn.execute(
                "SELECT id FROM stories WHERE project_id = ? ORDER BY version DESC LIMIT 1",
                (ctx.project_id,),
            ).fetchone()
            now = utc_now()
            if existing:
                conn.execute(
                    "UPDATE stories SET creative_brief_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(brief), now, existing["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO stories (id, project_id, version, title, creative_brief_json, created_at, updated_at)
                    VALUES (?, ?, 1, ?, ?, ?, ?)
                    """,
                    (new_id("story"), ctx.project_id, p["title"], json.dumps(brief), now, now),
                )
        ctx.log(f"Creative brief approved with {brief.get('recommended_scene_count', 4)} recommended scenes.")
        return AgentResult(
            output={"creative_brief": brief},
            provider_id=res.provider_id,
            model_name=res.model_name,
            tokens_used=res.tokens_used,
            resource_notes="Fallback deterministic planner" if res.is_fallback else "LLM generation",
        )


# ---------------------------------------------------------------------------
# AGENT 2: STORY WRITER
# ---------------------------------------------------------------------------
class StoryWriterAgent(BaseStudioAgent):
    agent_id = "story_writer"
    name = "Story Writer"
    role = "Develops structured story arc, conflict, characters summary, narration, and alternative cut."
    stage_key = "story_writer"
    stage_order = 2
    category = "text"
    dependencies = ["creative_director"]
    default_system_prompt = (
        "You are an animation Story Writer. Output JSON with keys: title, logline, synopsis, theme, conflict, "
        "act_structure ({beginning, middle, ending}), outline (list of {beat, summary}), "
        "characters_summary (list of {name, role, trait}), full_narration, alt_versions (list)."
    )
    default_params = {"temperature": 0.75}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        with db_session() as conn:
            st = row_to_dict(
                conn.execute("SELECT * FROM stories WHERE project_id = ? ORDER BY version DESC LIMIT 1", (ctx.project_id,)).fetchone()
            )
        brief = st.get("creative_brief", {}) if st else {}
        sys_p = ctx.stage_config.get("system_prompt") or self.default_system_prompt
        user_p = (
            f"Idea: {p['user_idea']}\nBrief: {json.dumps(brief)}\n"
            f"Target Duration: {p['target_duration_sec']}s\nLanguage: {p['language']}\nReturn valid JSON."
        )
        data, res = await _run_text_with_routing(
            ctx,
            sys_p,
            user_p,
            {
                "task": "story_writer",
                "title": p["title"],
                "user_idea": p["user_idea"],
                "animation_style": p["animation_style"],
                "mood": p["mood"],
                "target_duration_sec": p["target_duration_sec"],
                "language": p["language"],
            },
            temperature=float(ctx.stage_config.get("params", {}).get("temperature", 0.75)),
        )
        now = utc_now()
        with db_session() as conn:
            if st:
                conn.execute(
                    """
                    UPDATE stories SET title=?, logline=?, synopsis=?, theme=?, conflict=?,
                    act_structure_json=?, outline_json=?, full_narration=?, alt_versions_json=?, updated_at=?
                    WHERE id=?
                    """,
                    (
                        data.get("title", p["title"]),
                        data.get("logline", ""),
                        data.get("synopsis", ""),
                        data.get("theme", ""),
                        data.get("conflict", ""),
                        json.dumps(data.get("act_structure", {})),
                        json.dumps(data.get("outline", [])),
                        data.get("full_narration", ""),
                        json.dumps(data.get("alt_versions", [])),
                        now,
                        st["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO stories (
                        id, project_id, version, title, logline, synopsis, theme, conflict,
                        act_structure_json, outline_json, full_narration, alt_versions_json, created_at, updated_at
                    ) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id("story"),
                        ctx.project_id,
                        data.get("title", p["title"]),
                        data.get("logline", ""),
                        data.get("synopsis", ""),
                        data.get("theme", ""),
                        data.get("conflict", ""),
                        json.dumps(data.get("act_structure", {})),
                        json.dumps(data.get("outline", [])),
                        data.get("full_narration", ""),
                        json.dumps(data.get("alt_versions", [])),
                        now,
                        now,
                    ),
                )
        ctx.log(f"Story '{data.get('title', p['title'])}' structured with {len(data.get('outline', []))} narrative beats.")
        return AgentResult(output=data, provider_id=res.provider_id, model_name=res.model_name, tokens_used=res.tokens_used)


# ---------------------------------------------------------------------------
# AGENT 3: SCRIPT & SCENE BREAKDOWN AGENT
# ---------------------------------------------------------------------------
class ScriptBreakdownAgent(BaseStudioAgent):
    agent_id = "script_breakdown"
    name = "Script & Scene Breakdown"
    role = "Converts story into production scenes and shot lists with camera angles, prompts, and audio cues."
    stage_key = "script_breakdown"
    stage_order = 3
    category = "text"
    dependencies = ["story_writer"]
    default_system_prompt = (
        "You are an animation Script & Scene Breakdown director. Convert the story into JSON {'scenes': [...]}. "
        "Each scene has scene_code, title, location, time_of_day, characters_present, narration, dialogue ([{speaker, line}]), "
        "emotional_tone, visual_description, duration_sec, transition, audio_requirements, and shots ([...])."
    )
    default_params = {"temperature": 0.55}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        with db_session() as conn:
            st = row_to_dict(
                conn.execute("SELECT * FROM stories WHERE project_id = ? ORDER BY version DESC LIMIT 1", (ctx.project_id,)).fetchone()
            )
            chars = rows_to_list(conn.execute("SELECT * FROM characters WHERE project_id = ?", (ctx.project_id,)).fetchall())

        story_ctx = st or {}
        # Also pull story writer output if characters aren't persisted yet
        with db_session() as conn:
            sw_run = row_to_dict(
                conn.execute(
                    "SELECT output_json FROM agent_runs WHERE project_id = ? AND stage_key = 'story_writer'",
                    (ctx.project_id,),
                ).fetchone()
            )
        story_chars = sw_run.get("output", {}).get("characters_summary", []) if sw_run else []

        data, res = await _run_text_with_routing(
            ctx,
            ctx.stage_config.get("system_prompt") or self.default_system_prompt,
            f"Story: {json.dumps(story_ctx)}\nStyle: {p['animation_style']}\nDuration: {p['target_duration_sec']}s\nLanguage: {p['language']}\nReturn JSON.",
            {
                "task": "script_breakdown",
                "title": p["title"],
                "user_idea": p["user_idea"],
                "animation_style": p["animation_style"],
                "mood": p["mood"],
                "target_duration_sec": p["target_duration_sec"],
                "language": p["language"],
                "story": story_ctx,
                "characters": chars if chars else story_chars,
            },
            temperature=float(ctx.stage_config.get("params", {}).get("temperature", 0.55)),
        )
        scenes = data.get("scenes") or []
        if not scenes:
            raise ValueError("ScriptBreakdownAgent received 0 scenes")

        with db_session() as conn:
            # Replace unapproved scenes cleanly
            conn.execute("DELETE FROM shots WHERE project_id = ?", (ctx.project_id,))
            conn.execute("DELETE FROM scenes WHERE project_id = ?", (ctx.project_id,))
            for s_idx, sc in enumerate(scenes):
                sid = new_id("sc")
                sc_code = sc.get("scene_code") or f"SC-{s_idx + 1:02d}"
                sc_dur = float(sc.get("duration_sec") or 6.0)
                conn.execute(
                    """
                    INSERT INTO scenes (
                        id, project_id, order_index, scene_code, title, location, time_of_day,
                        characters_present_json, narration, dialogue_json, emotional_tone,
                        visual_description, duration_sec, transition, audio_requirements_json, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Completed')
                    """,
                    (
                        sid,
                        ctx.project_id,
                        s_idx,
                        sc_code,
                        sc.get("title", f"Scene {s_idx + 1}"),
                        sc.get("location", "Exterior"),
                        sc.get("time_of_day", "Day"),
                        json.dumps(sc.get("characters_present", [])),
                        sc.get("narration", ""),
                        json.dumps(sc.get("dialogue", [])),
                        sc.get("emotional_tone", "warm"),
                        sc.get("visual_description", ""),
                        sc_dur,
                        sc.get("transition", "fade"),
                        json.dumps(sc.get("audio_requirements", {})),
                    ),
                )
                shots = sc.get("shots") or [
                    {
                        "shot_code": f"{sc_code}-SH-01",
                        "camera_angle": "Wide",
                        "camera_movement": "Slow Push In",
                        "composition": "Rule of Thirds",
                        "subject": ", ".join(sc.get("characters_present", ["Lead"])),
                        "action": sc.get("narration", ""),
                        "environment": sc.get("location", ""),
                        "duration_sec": sc_dur,
                        "image_prompt": sc.get("visual_description", ""),
                        "animation_prompt": "Gentle camera motion",
                        "motion_preset": "parallax_25d",
                        "sound_requirements": sc.get("audio_requirements", {}).get("sfx", ""),
                    }
                ]
                for sh_idx, sh in enumerate(shots):
                    conn.execute(
                        """
                        INSERT INTO shots (
                            id, scene_id, project_id, order_index, shot_code, camera_angle,
                            camera_movement, composition, subject, action, environment,
                            duration_sec, image_prompt, animation_prompt, motion_preset,
                            sound_requirements, status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending')
                        """,
                        (
                            new_id("sh"),
                            sid,
                            ctx.project_id,
                            sh_idx,
                            sh.get("shot_code") or f"{sc_code}-SH-{sh_idx + 1:02d}",
                            sh.get("camera_angle", "Eye Level"),
                            sh.get("camera_movement", "Slow Push In"),
                            sh.get("composition", "Rule of Thirds"),
                            sh.get("subject", ""),
                            sh.get("action", ""),
                            sh.get("environment", sc.get("location", "")),
                            float(sh.get("duration_sec") or sc_dur),
                            sh.get("image_prompt", sc.get("visual_description", "")),
                            sh.get("animation_prompt", "Smooth cinematic drift"),
                            sh.get("motion_preset", "parallax_25d"),
                            sh.get("sound_requirements", ""),
                        ),
                    )
        ctx.log(f"Persisted {len(scenes)} production scenes and shots.")
        return AgentResult(output={"scenes": scenes}, provider_id=res.provider_id, model_name=res.model_name, tokens_used=res.tokens_used)


# ---------------------------------------------------------------------------
# AGENT 4: CHARACTER DESIGNER
# ---------------------------------------------------------------------------
class CharacterDesignerAgent(BaseStudioAgent):
    agent_id = "character_designer"
    name = "Character Designer"
    role = "Creates consistent Character Bible specs, voice profiles, and generates reference sheets without overwriting locked designs."
    stage_key = "character_designer"
    stage_order = 4
    category = "image"
    dependencies = ["story_writer"]
    default_system_prompt = (
        "You are a Character Designer. Output JSON {'characters': [...]} with name, role, age_desc, appearance, clothing, "
        "color_palette (hex list), facial_features, proportions, personality, voice_profile, reference_prompt."
    )
    default_params = {"width": 1024, "height": 576}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        with db_session() as conn:
            existing_chars = rows_to_list(
                conn.execute("SELECT * FROM characters WHERE project_id = ?", (ctx.project_id,)).fetchall()
            )
            sw_run = row_to_dict(
                conn.execute(
                    "SELECT output_json FROM agent_runs WHERE project_id = ? AND stage_key = 'story_writer'",
                    (ctx.project_id,),
                ).fetchone()
            )
        story_chars = sw_run.get("output", {}).get("characters_summary", []) if sw_run else []

        # Preserve locked/approved characters strictly!
        locked_names = {c["name"]: c for c in existing_chars if c.get("locked") or c.get("approved")}
        if locked_names:
            ctx.log(f"Protecting {len(locked_names)} locked/approved character(s) from overwrite.")

        data, text_res = await _run_text_with_routing(
            ctx,
            ctx.stage_config.get("system_prompt") or self.default_system_prompt,
            f"Characters to design: {json.dumps(story_chars)}\nStyle: {p['animation_style']}\nMood: {p['mood']}\nReturn JSON.",
            {
                "task": "character_designer",
                "title": p["title"],
                "user_idea": p["user_idea"],
                "animation_style": p["animation_style"],
                "mood": p["mood"],
                "language": p["language"],
                "story_characters": story_chars,
            },
        )
        chars_data = data.get("characters") or []
        proj_dir = safe_project_dir(ctx.project_id)
        now = utc_now()
        last_img_provider = text_res.provider_id
        last_img_model = text_res.model_name
        saved_chars: List[Dict[str, Any]] = []

        for ch in chars_data:
            cname = ch.get("name", "Character")
            existing = next((c for c in existing_chars if c["name"].lower() == cname.lower()), None)
            if existing and (existing.get("locked") or existing.get("approved")) and existing.get("reference_asset_id"):
                ctx.log(f"Preserved approved/locked reference for '{cname}'.")
                saved_chars.append(existing)
                continue

            cid = existing["id"] if existing else new_id("char")
            palette = ch.get("color_palette") or ["#1e293b", "#38bdf8", "#f59e0b"]
            voice_prof = ch.get("voice_profile") or {"gender": "feminine", "speed": 1.0, "pitch": 52}
            ref_prompt = ch.get("reference_prompt") or f"Character reference sheet of {cname}, {p['animation_style']}"

            # Render character reference sheet image
            fname = f"char_{cid}.png"
            out_path = proj_dir / "assets" / fname
            t0 = time.monotonic()
            img_res = await _run_image_with_routing(
                ctx,
                prompt=ref_prompt,
                output_path=out_path,
                width=1024,
                height=576,
                style=p["animation_style"],
                metadata={
                    "kind": "character_sheet",
                    "name": cname,
                    "role": ch.get("role", "Lead"),
                    "color_palette": palette,
                    "appearance": ch.get("appearance", ""),
                    "clothing": ch.get("clothing", ""),
                    "proportions": ch.get("proportions", ""),
                    "personality": ch.get("personality", ""),
                    "voice_summary": f"{voice_prof.get('gender', 'neutral')} · rate {voice_prof.get('speed', 1.0)}x",
                },
            )
            dur_ms = int((time.monotonic() - t0) * 1000)
            last_img_provider = img_res.provider_id
            last_img_model = img_res.model_name
            ref_ast_id = record_asset(
                project_id=ctx.project_id,
                asset_type="char_ref",
                filename=fname,
                file_path=str(out_path),
                mime_type="image/png",
                size_bytes=out_path.stat().st_size,
                source_provider=img_res.provider_id,
                source_model=img_res.model_name,
                prompt=ref_prompt,
                license_name=img_res.license_name,
                character_id=cid,
                width=img_res.width,
                height=img_res.height,
                stage_key=self.stage_key,
                agent_id=self.agent_id,
                duration_ms=dur_ms,
            )

            with db_session() as conn:
                if existing:
                    conn.execute(
                        """
                        UPDATE characters SET role=?, age_desc=?, appearance=?, clothing=?,
                        color_palette_json=?, facial_features=?, proportions=?, personality=?,
                        voice_profile_json=?, reference_prompt=?, reference_asset_id=?, updated_at=?
                        WHERE id=?
                        """,
                        (
                            ch.get("role", "Supporting"),
                            ch.get("age_desc", ""),
                            ch.get("appearance", ""),
                            ch.get("clothing", ""),
                            json.dumps(palette),
                            ch.get("facial_features", ""),
                            ch.get("proportions", ""),
                            ch.get("personality", ""),
                            json.dumps(voice_prof),
                            ref_prompt,
                            ref_ast_id,
                            now,
                            cid,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO characters (
                            id, project_id, name, role, age_desc, appearance, clothing,
                            color_palette_json, facial_features, proportions, personality,
                            voice_profile_json, reference_prompt, reference_asset_id, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            cid,
                            ctx.project_id,
                            cname,
                            ch.get("role", "Supporting"),
                            ch.get("age_desc", ""),
                            ch.get("appearance", ""),
                            ch.get("clothing", ""),
                            json.dumps(palette),
                            ch.get("facial_features", ""),
                            ch.get("proportions", ""),
                            ch.get("personality", ""),
                            json.dumps(voice_prof),
                            ref_prompt,
                            ref_ast_id,
                            now,
                            now,
                        ),
                    )
            saved_chars.append({**ch, "id": cid, "reference_asset_id": ref_ast_id})
        ctx.log(f"Character Bible updated with {len(saved_chars)} character design(s).")
        return AgentResult(
            output={"characters": saved_chars},
            provider_id=last_img_provider,
            model_name=last_img_model,
            tokens_used=text_res.tokens_used,
        )


# ---------------------------------------------------------------------------
# AGENT 5: STORYBOARD ARTIST
# ---------------------------------------------------------------------------
class StoryboardArtistAgent(BaseStudioAgent):
    agent_id = "storyboard_artist"
    name = "Storyboard Artist"
    role = "Generates editable storyboard panels with framing guides, camera indicators, and shot continuity."
    stage_key = "storyboard_artist"
    stage_order = 5
    category = "image"
    dependencies = ["script_breakdown"]
    default_system_prompt = "Generate clean storyboard panels and framing continuity per shot."
    default_params = {"width": 960, "height": 540}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        with db_session() as conn:
            scenes = rows_to_list(
                conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            shots = rows_to_list(
                conn.execute("SELECT * FROM shots WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
        if not scenes or not shots:
            raise RuntimeError("No scenes/shots available. Run Script Breakdown first.")

        scene_map = {s["id"]: s for s in scenes}
        proj_dir = safe_project_dir(ctx.project_id)
        w, h = get_target_dimensions(p["aspect_ratio"], "480p")
        boards: List[Dict[str, Any]] = []
        used_provider = "local_canvas_illustrator"
        used_model = "layered-vector-illustrator-v1"

        for sh in shots:
            sc = scene_map.get(sh["scene_id"], {})
            fname = f"sb_{sh['id']}.png"
            out_path = proj_dir / "assets" / fname
            prompt = sh.get("image_prompt") or sc.get("visual_description") or sh.get("action") or sc.get("title", "")
            t0 = time.monotonic()
            img_res = await _run_image_with_routing(
                ctx,
                prompt=f"Storyboard sketch panel: {prompt}",
                output_path=out_path,
                width=w,
                height=h,
                style="Storyboard Pencil & Tonal Sketch",
                metadata={
                    "kind": "storyboard",
                    "shot_code": sh["shot_code"],
                    "camera_angle": sh["camera_angle"],
                    "camera_movement": sh["camera_movement"],
                },
            )
            dur_ms = int((time.monotonic() - t0) * 1000)
            used_provider = img_res.provider_id
            used_model = img_res.model_name
            ast_id = record_asset(
                project_id=ctx.project_id,
                asset_type="storyboard",
                filename=fname,
                file_path=str(out_path),
                mime_type="image/png",
                size_bytes=out_path.stat().st_size,
                source_provider=img_res.provider_id,
                source_model=img_res.model_name,
                prompt=prompt,
                license_name=img_res.license_name,
                scene_id=sh["scene_id"],
                shot_id=sh["id"],
                width=img_res.width,
                height=img_res.height,
                stage_key=self.stage_key,
                agent_id=self.agent_id,
                duration_ms=dur_ms,
            )
            with db_session() as conn:
                conn.execute("UPDATE shots SET storyboard_asset_id = ?, status = 'Storyboard Ready' WHERE id = ?", (ast_id, sh["id"]))
            boards.append({"shot_id": sh["id"], "shot_code": sh["shot_code"], "storyboard_asset_id": ast_id})

        ctx.log(f"Generated {len(boards)} storyboard framing panel(s).")
        return AgentResult(output={"storyboards": boards}, provider_id=used_provider, model_name=used_model)


# ---------------------------------------------------------------------------
# AGENT 6: VISUAL GENERATION AGENT
# ---------------------------------------------------------------------------
class VisualGenerationAgent(BaseStudioAgent):
    agent_id = "visual_generator"
    name = "Visual Generation Agent"
    role = "Produces high-resolution scene artwork and separated background/character layers using Character Bible consistency."
    stage_key = "visual_generator"
    stage_order = 6
    category = "image"
    dependencies = ["character_designer", "storyboard_artist"]
    default_system_prompt = "Generate consistent scene keyframes and parallax layers honoring Character Bible palettes."
    default_params = {}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        with db_session() as conn:
            scenes = rows_to_list(
                conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            shots = rows_to_list(
                conn.execute("SELECT * FROM shots WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            chars = rows_to_list(conn.execute("SELECT * FROM characters WHERE project_id = ?", (ctx.project_id,)).fetchall())

        if not shots:
            raise RuntimeError("No shots to generate visuals for.")

        scene_map = {s["id"]: s for s in scenes}
        char_palettes = [c.get("color_palette") or ["#1e293b", "#38bdf8", "#f59e0b"] for c in chars]
        w, h = get_target_dimensions(p["aspect_ratio"], p["resolution"])
        proj_dir = safe_project_dir(ctx.project_id)
        visuals: List[Dict[str, Any]] = []
        used_provider = "local_canvas_illustrator"
        used_model = "layered-vector-illustrator-v1"

        for sh in shots:
            sc = scene_map.get(sh["scene_id"], {})
            fname = f"vis_{sh['id']}.png"
            out_path = proj_dir / "assets" / fname
            char_notes = "; ".join(f"{c['name']}: {c.get('clothing','')}" for c in chars[:3])
            full_prompt = f"{sh.get('image_prompt') or sc.get('visual_description', '')}. Characters: {char_notes}. Style: {p['animation_style']}."
            t0 = time.monotonic()
            img_res = await _run_image_with_routing(
                ctx,
                prompt=full_prompt,
                output_path=out_path,
                width=w,
                height=h,
                style=p["animation_style"],
                metadata={
                    "kind": "scene",
                    "time_of_day": sc.get("time_of_day", "Day"),
                    "emotional_tone": sc.get("emotional_tone", "warm"),
                    "characters_present": sc.get("characters_present", []),
                    "character_palettes": char_palettes,
                    "scene_label": f"{sc.get('scene_code', '')} · {sc.get('title', '')}",
                },
            )
            dur_ms = int((time.monotonic() - t0) * 1000)
            used_provider = img_res.provider_id
            used_model = img_res.model_name
            vis_ast_id = record_asset(
                project_id=ctx.project_id,
                asset_type="image",
                filename=fname,
                file_path=str(out_path),
                mime_type="image/png",
                size_bytes=out_path.stat().st_size,
                source_provider=img_res.provider_id,
                source_model=img_res.model_name,
                prompt=full_prompt,
                license_name=img_res.license_name,
                scene_id=sh["scene_id"],
                shot_id=sh["id"],
                width=img_res.width,
                height=img_res.height,
                stage_key=self.stage_key,
                agent_id=self.agent_id,
                duration_ms=dur_ms,
            )

            bg_id = None
            fg_id = None
            if img_res.bg_layer_path and img_res.bg_layer_path.exists():
                bg_id = record_asset(
                    project_id=ctx.project_id,
                    asset_type="bg_layer",
                    filename=img_res.bg_layer_path.name,
                    file_path=str(img_res.bg_layer_path),
                    mime_type="image/png",
                    size_bytes=img_res.bg_layer_path.stat().st_size,
                    source_provider=img_res.provider_id,
                    source_model=img_res.model_name,
                    prompt=full_prompt,
                    license_name=img_res.license_name,
                    scene_id=sh["scene_id"],
                    shot_id=sh["id"],
                    width=img_res.width,
                    height=img_res.height,
                )
            if img_res.fg_layer_path and img_res.fg_layer_path.exists():
                fg_id = record_asset(
                    project_id=ctx.project_id,
                    asset_type="fg_layer",
                    filename=img_res.fg_layer_path.name,
                    file_path=str(img_res.fg_layer_path),
                    mime_type="image/png",
                    size_bytes=img_res.fg_layer_path.stat().st_size,
                    source_provider=img_res.provider_id,
                    source_model=img_res.model_name,
                    prompt=full_prompt,
                    license_name=img_res.license_name,
                    scene_id=sh["scene_id"],
                    shot_id=sh["id"],
                    width=img_res.width,
                    height=img_res.height,
                )

            with db_session() as conn:
                conn.execute(
                    """
                    UPDATE shots SET visual_asset_id = ?, bg_layer_asset_id = ?, fg_layer_asset_id = ?, status = 'Visual Ready'
                    WHERE id = ?
                    """,
                    (vis_ast_id, bg_id, fg_id, sh["id"]),
                )
            visuals.append({"shot_id": sh["id"], "visual_asset_id": vis_ast_id, "has_parallax_layers": bool(bg_id and fg_id)})

        ctx.log(f"Generated {len(visuals)} visual scene keyframe(s) via {used_provider}.")
        return AgentResult(output={"visuals": visuals}, provider_id=used_provider, model_name=used_model)


# ---------------------------------------------------------------------------
# AGENT 7: ANIMATION AGENT
# ---------------------------------------------------------------------------
class AnimationAgent(BaseStudioAgent):
    agent_id = "animation_agent"
    name = "Animation Agent"
    role = "Converts scene visuals into animated MP4 clips using generative video or functional FFmpeg 2.5D parallax & Ken Burns motion."
    stage_key = "animation_agent"
    stage_order = 7
    category = "video"
    dependencies = ["visual_generator"]
    default_system_prompt = "Animate each shot cleanly with honest reporting of motion fallback vs generative video."
    default_params = {}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        with db_session() as conn:
            shots = rows_to_list(
                conn.execute("SELECT * FROM shots WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            assets = {
                a["id"]: a
                for a in rows_to_list(conn.execute("SELECT * FROM assets WHERE project_id = ?", (ctx.project_id,)).fetchall())
            }
        if not shots:
            raise RuntimeError("No shots found for animation.")

        hw_mode = p["hardware_mode"]
        preferred = ctx.stage_config.get("provider_id") or None
        candidates = provider_registry.ordered_candidates("video", hw_mode, preferred)
        w, h = get_target_dimensions(p["aspect_ratio"], p["resolution"])
        fps = int(p["fps"] or 24)
        proj_dir = safe_project_dir(ctx.project_id)

        animated: List[Dict[str, Any]] = []
        used_provider = "ffmpeg_motion"
        used_model = "parallax_25d"

        for sh in shots:
            vis_id = sh.get("visual_asset_id") or sh.get("storyboard_asset_id")
            if not vis_id or vis_id not in assets:
                raise RuntimeError(f"Shot {sh['shot_code']} has no visual asset yet")
            vis_path = Path(assets[vis_id]["file_path"])
            bg_path = Path(assets[sh["bg_layer_asset_id"]]["file_path"]) if sh.get("bg_layer_asset_id") in assets else None
            fg_path = Path(assets[sh["fg_layer_asset_id"]]["file_path"]) if sh.get("fg_layer_asset_id") in assets else None

            out_mp4 = proj_dir / "assets" / f"anim_{sh['id']}.mp4"
            dur = max(2.0, float(sh.get("duration_sec") or 6.0))
            preset = sh.get("motion_preset") or "parallax_25d"
            vid_res = None
            last_err = None

            for pid in candidates:
                inst = provider_registry.get_instance(pid)
                cfg = provider_registry.get_provider_config(pid)
                if not inst or not cfg or not cfg.get("enabled"):
                    continue
                try:
                    t0 = time.monotonic()
                    vid_res = await inst.generate_video(  # type: ignore[attr-defined]
                        image_path=vis_path,
                        output_path=out_mp4,
                        duration_sec=dur,
                        fps=fps,
                        width=w,
                        height=h,
                        motion_preset=preset,
                        prompt=sh.get("animation_prompt", ""),
                        model=cfg.get("selected_model", ""),
                        base_url=cfg.get("base_url", ""),
                        bg_layer_path=bg_path,
                        fg_layer_path=fg_path,
                    )
                    dur_ms = int((time.monotonic() - t0) * 1000)
                    break
                except Exception as exc:
                    last_err = str(exc)
                    ctx.log(f"Video provider '{pid}' unavailable/failed ({last_err}); continuing to fallback.")
                    continue

            if vid_res is None:
                raise RuntimeError(f"Animation failed for {sh['shot_code']}: {last_err}")

            used_provider = vid_res.provider_id
            used_model = vid_res.model_name
            anim_ast_id = record_asset(
                project_id=ctx.project_id,
                asset_type="video",
                filename=out_mp4.name,
                file_path=str(out_mp4),
                mime_type="video/mp4",
                size_bytes=out_mp4.stat().st_size,
                source_provider=vid_res.provider_id,
                source_model=vid_res.model_name,
                prompt=sh.get("animation_prompt", ""),
                license_name=vid_res.license_name,
                scene_id=sh["scene_id"],
                shot_id=sh["id"],
                duration_sec=vid_res.duration_sec,
                width=vid_res.width,
                height=vid_res.height,
                metadata={"motion_mode": vid_res.motion_mode, "is_generative_ai": vid_res.is_generative_ai},
                stage_key=self.stage_key,
                agent_id=self.agent_id,
                duration_ms=dur_ms,
            )
            with db_session() as conn:
                conn.execute("UPDATE shots SET animation_asset_id = ?, status = 'Animated' WHERE id = ?", (anim_ast_id, sh["id"]))
            animated.append(
                {
                    "shot_id": sh["id"],
                    "animation_asset_id": anim_ast_id,
                    "motion_mode": vid_res.motion_mode,
                    "is_generative_ai": vid_res.is_generative_ai,
                }
            )

        ctx.log(f"Animated {len(animated)} shot clip(s) via '{used_provider}' ({used_model}).")
        return AgentResult(
            output={"animated_shots": animated},
            provider_id=used_provider,
            model_name=used_model,
            resource_notes="Motion fallback (FFmpeg Ken Burns / 2.5D parallax)" if used_provider == "ffmpeg_motion" else "Generative/3D",
        )


# ---------------------------------------------------------------------------
# AGENT 8: VOICE ACTOR
# ---------------------------------------------------------------------------
class VoiceActorAgent(BaseStudioAgent):
    agent_id = "voice_actor"
    name = "Voice Actor"
    role = "Assigns distinct voices to Narrator and Characters, synthesizes narration & dialogue audio per scene."
    stage_key = "voice_actor"
    stage_order = 8
    category = "speech"
    dependencies = ["script_breakdown", "character_designer"]
    default_system_prompt = "Synthesize expressive narration and character dialogue audio clips with accurate timing."
    default_params = {"narrator_speed": 1.0, "narrator_pitch": 46}

    async def _synthesize_line(self, ctx: AgentExecutionContext, text: str, out_path: Path, voice_id: str, speed: float, pitch: int):
        hw_mode = ctx.project["hardware_mode"]
        preferred = ctx.stage_config.get("provider_id") or None
        candidates = provider_registry.ordered_candidates("speech", hw_mode, preferred)
        last_err = None
        for pid in candidates:
            inst = provider_registry.get_instance(pid)
            cfg = provider_registry.get_provider_config(pid)
            if not inst or not cfg or not cfg.get("enabled"):
                continue
            try:
                return await inst.synthesize(  # type: ignore[attr-defined]
                    text=text,
                    output_path=out_path,
                    voice_id=voice_id,
                    language=ctx.project.get("language", "en"),
                    speed=speed,
                    pitch=pitch,
                    model=cfg.get("selected_model", ""),
                )
            except Exception as exc:
                last_err = str(exc)
                ctx.log(f"Speech provider '{pid}' skipped: {last_err}")
                continue
        raise RuntimeError(f"All speech providers failed: {last_err}")

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        with db_session() as conn:
            scenes = rows_to_list(
                conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            chars = rows_to_list(conn.execute("SELECT * FROM characters WHERE project_id = ?", (ctx.project_id,)).fetchall())
        if not scenes:
            raise RuntimeError("No scenes available for voice generation.")

        char_voices = {c["name"].lower(): (c.get("voice_profile") or {}) for c in chars}
        proj_dir = safe_project_dir(ctx.project_id)
        lang = p.get("language", "en")
        narr_voice = "id+m3" if str(lang).startswith("id") else "en+m7"

        generated_clips: List[Dict[str, Any]] = []
        used_provider = "espeak_ng"
        used_model = "espeak-ng-formant"

        # Clear previous voice tracks so regeneration stays clean
        with db_session() as conn:
            conn.execute("DELETE FROM audio_tracks WHERE project_id = ? AND track_type IN ('narration', 'dialogue')", (ctx.project_id,))

        order_counter = 0
        for sc in scenes:
            sc_idx = sc["order_index"]
            # 1. Scene Narration
            narr_text = str(sc.get("narration") or "").strip()
            if narr_text:
                out_p = proj_dir / "assets" / f"voice_narr_{sc['id']}.wav"
                t0 = time.monotonic()
                sp_res = await self._synthesize_line(
                    ctx,
                    narr_text,
                    out_p,
                    narr_voice,
                    float(ctx.stage_config.get("params", {}).get("narrator_speed", 1.0)),
                    int(ctx.stage_config.get("params", {}).get("narrator_pitch", 45)),
                )
                dur_ms = int((time.monotonic() - t0) * 1000)
                used_provider = sp_res.provider_id
                used_model = sp_res.model_name
                ast_id = record_asset(
                    project_id=ctx.project_id,
                    asset_type="voice",
                    filename=sp_res.file_path.name,
                    file_path=str(sp_res.file_path),
                    mime_type="audio/wav",
                    size_bytes=sp_res.file_path.stat().st_size,
                    source_provider=sp_res.provider_id,
                    source_model=sp_res.model_name,
                    prompt=narr_text,
                    license_name=sp_res.license_name,
                    scene_id=sc["id"],
                    duration_sec=sp_res.duration_sec,
                    metadata={"speaker": "Narrator", "voice_id": sp_res.voice_id, "text": narr_text, "kind": "narration"},
                    stage_key=self.stage_key,
                    agent_id=self.agent_id,
                    duration_ms=dur_ms,
                )
                with db_session() as conn:
                    conn.execute(
                        """
                        INSERT INTO audio_tracks (
                            id, project_id, scene_id, track_type, label, asset_id,
                            start_sec, duration_sec, volume, order_index
                        ) VALUES (?, ?, ?, 'narration', ?, ?, 0.0, ?, 1.0, ?)
                        """,
                        (new_id("atrk"), ctx.project_id, sc["id"], f"{sc['scene_code']} Narration", ast_id, sp_res.duration_sec, order_counter),
                    )
                order_counter += 1
                generated_clips.append({"scene_code": sc["scene_code"], "speaker": "Narrator", "asset_id": ast_id, "duration_sec": sp_res.duration_sec})

            # 2. Scene Dialogue Lines
            for d_idx, dl in enumerate(sc.get("dialogue") or []):
                speaker = str(dl.get("speaker") or "Character").strip()
                line_text = str(dl.get("line") or "").strip()
                if not line_text:
                    continue
                vp = char_voices.get(speaker.lower(), {})
                v_id = vp.get("preferred_voice") or ("id+f3" if str(lang).startswith("id") else ("en+f3" if d_idx % 2 == 0 else "en+m3"))
                v_speed = float(vp.get("speed") or 1.02)
                v_pitch = int(vp.get("pitch") or 54)
                out_p = proj_dir / "assets" / f"voice_dlg_{sc['id']}_{d_idx}.wav"
                t0 = time.monotonic()
                sp_res = await self._synthesize_line(ctx, line_text, out_p, v_id, v_speed, v_pitch)
                dur_ms = int((time.monotonic() - t0) * 1000)
                used_provider = sp_res.provider_id
                used_model = sp_res.model_name
                ast_id = record_asset(
                    project_id=ctx.project_id,
                    asset_type="voice",
                    filename=sp_res.file_path.name,
                    file_path=str(sp_res.file_path),
                    mime_type="audio/wav",
                    size_bytes=sp_res.file_path.stat().st_size,
                    source_provider=sp_res.provider_id,
                    source_model=sp_res.model_name,
                    prompt=line_text,
                    license_name=sp_res.license_name,
                    scene_id=sc["id"],
                    duration_sec=sp_res.duration_sec,
                    metadata={"speaker": speaker, "voice_id": sp_res.voice_id, "text": line_text, "kind": "dialogue"},
                    stage_key=self.stage_key,
                    agent_id=self.agent_id,
                    duration_ms=dur_ms,
                )
                with db_session() as conn:
                    conn.execute(
                        """
                        INSERT INTO audio_tracks (
                            id, project_id, scene_id, track_type, label, asset_id,
                            start_sec, duration_sec, volume, order_index
                        ) VALUES (?, ?, ?, 'dialogue', ?, ?, 0.0, ?, 1.05, ?)
                        """,
                        (new_id("atrk"), ctx.project_id, sc["id"], f"{sc['scene_code']} · {speaker}", ast_id, sp_res.duration_sec, order_counter),
                    )
                order_counter += 1
                generated_clips.append({"scene_code": sc["scene_code"], "speaker": speaker, "asset_id": ast_id, "duration_sec": sp_res.duration_sec})

        ctx.log(f"Synthesized {len(generated_clips)} voice clip(s) via {used_provider}.")
        return AgentResult(output={"voice_clips": generated_clips}, provider_id=used_provider, model_name=used_model)


# ---------------------------------------------------------------------------
# AGENT 9: SOUND DESIGNER
# ---------------------------------------------------------------------------
class SoundDesignerAgent(BaseStudioAgent):
    agent_id = "sound_designer"
    name = "Sound Designer"
    role = "Produces scene sound effects, atmospheric ambience, and mood-matched musical score while tracking licenses."
    stage_key = "sound_designer"
    stage_order = 9
    category = "audio"
    dependencies = ["script_breakdown"]
    default_system_prompt = "Generate atmospheric SFX, ambience, and background music stems with tracked licensing."
    default_params = {"music_volume": 0.22, "sfx_volume": 0.55}

    async def _gen_audio_with_routing(self, ctx: AgentExecutionContext, prompt: str, out_path: Path, kind: str, mood: str, dur: float):
        hw_mode = ctx.project["hardware_mode"]
        preferred = ctx.stage_config.get("provider_id") or None
        candidates = provider_registry.ordered_candidates("audio", hw_mode, preferred)
        last_err = None
        for pid in candidates:
            inst = provider_registry.get_instance(pid)
            cfg = provider_registry.get_provider_config(pid)
            if not inst or not cfg or not cfg.get("enabled"):
                continue
            if cfg.get("requires_api_key") and not cfg.get("has_api_key"):
                continue
            try:
                return await inst.generate_audio(prompt=prompt, output_path=out_path, kind=kind, mood=mood, duration_sec=dur)  # type: ignore[attr-defined]
            except Exception as exc:
                last_err = str(exc)
                ctx.log(f"Audio provider '{pid}' skipped: {last_err}")
                continue
        raise RuntimeError(f"All audio providers failed: {last_err}")

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        with db_session() as conn:
            scenes = rows_to_list(
                conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            conn.execute("DELETE FROM audio_tracks WHERE project_id = ? AND track_type IN ('sfx', 'music')", (ctx.project_id,))
        if not scenes:
            raise RuntimeError("No scenes available for sound design.")

        proj_dir = safe_project_dir(ctx.project_id)
        sfx_list: List[Dict[str, Any]] = []
        total_dur = sum(float(s.get("duration_sec") or 6.0) for s in scenes)
        used_provider = "local_audio_synth"
        used_model = "procedural-dsp-audio-v1"

        # 1. Per-scene SFX / Ambience
        for idx, sc in enumerate(scenes):
            req = sc.get("audio_requirements") or {}
            sfx_prompt = str(req.get("sfx") or req.get("ambience") or "soft ambient wind chime")
            out_sfx = proj_dir / "assets" / f"sfx_{sc['id']}.wav"
            t0 = time.monotonic()
            aud_res = await self._gen_audio_with_routing(
                ctx,
                prompt=sfx_prompt,
                out_path=out_sfx,
                kind="sfx",
                mood=sc.get("emotional_tone", "warm"),
                dur=min(4.0, float(sc.get("duration_sec") or 4.0)),
            )
            dur_ms = int((time.monotonic() - t0) * 1000)
            used_provider = aud_res.provider_id
            used_model = aud_res.model_name
            ast_id = record_asset(
                project_id=ctx.project_id,
                asset_type="sfx",
                filename=aud_res.file_path.name,
                file_path=str(aud_res.file_path),
                mime_type="audio/wav" if aud_res.file_path.suffix == ".wav" else "audio/mpeg",
                size_bytes=aud_res.file_path.stat().st_size,
                source_provider=aud_res.provider_id,
                source_model=aud_res.model_name,
                prompt=sfx_prompt,
                license_name=aud_res.license_name,
                source_url=aud_res.source_url,
                scene_id=sc["id"],
                duration_sec=aud_res.duration_sec,
                metadata={"attribution": aud_res.attribution},
                stage_key=self.stage_key,
                agent_id=self.agent_id,
                duration_ms=dur_ms,
            )
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO audio_tracks (
                        id, project_id, scene_id, track_type, label, asset_id,
                        start_sec, duration_sec, volume, order_index
                    ) VALUES (?, ?, ?, 'sfx', ?, ?, 0.0, ?, ?, ?)
                    """,
                    (
                        new_id("atrk"),
                        ctx.project_id,
                        sc["id"],
                        f"{sc['scene_code']} SFX",
                        ast_id,
                        aud_res.duration_sec,
                        float(ctx.stage_config.get("params", {}).get("sfx_volume", 0.55)),
                        idx,
                    ),
                )
            sfx_list.append({"scene_code": sc["scene_code"], "asset_id": ast_id, "license": aud_res.license_name})

        # 2. Full Background Score
        music_out = proj_dir / "assets" / f"music_score_{ctx.project_id}.wav"
        m_res = await self._gen_audio_with_routing(
            ctx,
            prompt=f"Animated short film background score, mood {p['mood']}",
            out_path=music_out,
            kind="music",
            mood=p["mood"],
            dur=max(8.0, total_dur + 4.0),
        )
        m_ast_id = record_asset(
            project_id=ctx.project_id,
            asset_type="music",
            filename=m_res.file_path.name,
            file_path=str(m_res.file_path),
            mime_type="audio/wav",
            size_bytes=m_res.file_path.stat().st_size,
            source_provider=m_res.provider_id,
            source_model=m_res.model_name,
            prompt=f"Score: {p['mood']}",
            license_name=m_res.license_name,
            source_url=m_res.source_url,
            duration_sec=m_res.duration_sec,
            metadata={"attribution": m_res.attribution},
            stage_key=self.stage_key,
            agent_id=self.agent_id,
        )
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO audio_tracks (
                    id, project_id, scene_id, track_type, label, asset_id,
                    start_sec, duration_sec, volume, order_index
                ) VALUES (?, ?, NULL, 'music', 'Main Score Bed', ?, 0.0, ?, ?, 99)
                """,
                (
                    new_id("atrk"),
                    ctx.project_id,
                    m_ast_id,
                    m_res.duration_sec,
                    float(ctx.stage_config.get("params", {}).get("music_volume", 0.22)),
                ),
            )

        ctx.log(f"Generated {len(sfx_list)} SFX track(s) and 1 background score stem (CC0/tracked).")
        return AgentResult(output={"sfx": sfx_list, "music_asset_id": m_ast_id}, provider_id=used_provider, model_name=used_model)


# ---------------------------------------------------------------------------
# AGENT 10: EDITOR
# ---------------------------------------------------------------------------
class EditorAgent(BaseStudioAgent):
    agent_id = "editor"
    name = "Editor"
    role = "Assembles video/audio/subtitle timelines, synchronizes scene durations to speech, and renders final MP4 via FFmpeg."
    stage_key = "editor"
    stage_order = 10
    category = "subtitle"
    dependencies = ["animation_agent", "voice_actor", "sound_designer"]
    default_system_prompt = "Assemble synchronized multi-track timeline, generate SRT/VTT subtitles, and export MP4."
    default_params = {"burn_subtitles": True}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        p = ctx.project
        proj_dir = safe_project_dir(ctx.project_id)

        with db_session() as conn:
            scenes = rows_to_list(
                conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            shots = rows_to_list(
                conn.execute("SELECT * FROM shots WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            audio_tracks = rows_to_list(
                conn.execute("SELECT * FROM audio_tracks WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            assets = {
                a["id"]: a
                for a in rows_to_list(conn.execute("SELECT * FROM assets WHERE project_id = ?", (ctx.project_id,)).fetchall())
            }
            conn.execute("DELETE FROM video_tracks WHERE project_id = ?", (ctx.project_id,))
            conn.execute("DELETE FROM subtitle_tracks WHERE project_id = ?", (ctx.project_id,))

        if not scenes:
            raise RuntimeError("No scenes to assemble.")

        # Group shots and voice clips per scene and synchronize timeline offsets!
        shots_by_scene: Dict[str, List[Dict[str, Any]]] = {}
        for sh in shots:
            shots_by_scene.setdefault(sh["scene_id"], []).append(sh)

        voices_by_scene: Dict[str, List[Dict[str, Any]]] = {}
        sfx_by_scene: Dict[str, List[Dict[str, Any]]] = {}
        music_tracks: List[Dict[str, Any]] = []
        for tr in audio_tracks:
            if tr["track_type"] in {"narration", "dialogue"} and tr.get("scene_id"):
                voices_by_scene.setdefault(tr["scene_id"], []).append(tr)
            elif tr["track_type"] == "sfx" and tr.get("scene_id"):
                sfx_by_scene.setdefault(tr["scene_id"], []).append(tr)
            elif tr["track_type"] == "music":
                music_tracks.append(tr)

        cursor = 0.0
        video_segments: List[Dict[str, Any]] = []
        audio_mix_items: List[Dict[str, Any]] = []
        subtitle_cues: List[Dict[str, Any]] = []
        sub_order = 0

        with db_session() as conn:
            for s_idx, sc in enumerate(scenes):
                sid = sc["id"]
                sc_voices = voices_by_scene.get(sid, [])
                # Calculate speech span inside this scene (0.35s lead-in + gaps + 0.45s tail)
                speech_cursor = cursor + 0.35
                for vtr in sc_voices:
                    ast = assets.get(vtr.get("asset_id"))
                    if not ast:
                        continue
                    vdur = float(vtr.get("duration_sec") or ast.get("duration_sec") or 2.0)
                    conn.execute("UPDATE audio_tracks SET start_sec = ? WHERE id = ?", (round(speech_cursor, 3), vtr["id"]))
                    audio_mix_items.append(
                        {
                            "file_path": ast["file_path"],
                            "start_sec": round(speech_cursor, 3),
                            "duration_sec": vdur,
                            "volume": float(vtr.get("volume") or 1.0),
                            "muted": bool(vtr.get("muted")),
                            "track_type": vtr["track_type"],
                        }
                    )
                    meta = ast.get("metadata") or {}
                    text_line = str(meta.get("text") or ast.get("prompt") or "").strip()
                    speaker = str(meta.get("speaker") or "Narrator")
                    if text_line:
                        cue_id = new_id("sub")
                        c_start = round(speech_cursor, 3)
                        c_end = round(speech_cursor + vdur, 3)
                        conn.execute(
                            """
                            INSERT INTO subtitle_tracks (id, project_id, scene_id, order_index, start_sec, end_sec, speaker, text_content)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (cue_id, ctx.project_id, sid, sub_order, c_start, c_end, speaker, text_line),
                        )
                        subtitle_cues.append({"start_sec": c_start, "end_sec": c_end, "speaker": speaker, "text_content": text_line})
                        sub_order += 1
                    speech_cursor += vdur + 0.35

                needed_speech_dur = (speech_cursor - cursor) + 0.3
                sc_dur = max(float(sc.get("duration_sec") or 6.0), needed_speech_dur)
                conn.execute("UPDATE scenes SET duration_sec = ? WHERE id = ?", (round(sc_dur, 2), sid))

                # Place SFX at scene start + 0.15s
                for sfx_tr in sfx_by_scene.get(sid, []):
                    ast = assets.get(sfx_tr.get("asset_id"))
                    if not ast:
                        continue
                    conn.execute("UPDATE audio_tracks SET start_sec = ? WHERE id = ?", (round(cursor + 0.15, 3), sfx_tr["id"]))
                    audio_mix_items.append(
                        {
                            "file_path": ast["file_path"],
                            "start_sec": round(cursor + 0.15, 3),
                            "duration_sec": float(sfx_tr.get("duration_sec") or 3.0),
                            "volume": float(sfx_tr.get("volume") or 0.55),
                            "muted": bool(sfx_tr.get("muted")),
                            "track_type": "sfx",
                        }
                    )

                sc_shots = shots_by_scene.get(sid, [])
                primary_shot = sc_shots[0] if sc_shots else None
                clip_ast_id = None
                if primary_shot:
                    clip_ast_id = primary_shot.get("animation_asset_id") or primary_shot.get("visual_asset_id") or primary_shot.get("storyboard_asset_id")
                if not clip_ast_id or clip_ast_id not in assets:
                    raise RuntimeError(f"Scene {sc['scene_code']} lacks visual/video clip for assembly")

                conn.execute(
                    """
                    INSERT INTO video_tracks (
                        id, project_id, scene_id, shot_id, asset_id, order_index,
                        start_sec, duration_sec, transition
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id("vtrk"),
                        ctx.project_id,
                        sid,
                        primary_shot["id"] if primary_shot else None,
                        clip_ast_id,
                        s_idx,
                        round(cursor, 3),
                        round(sc_dur, 3),
                        sc.get("transition", "fade"),
                    ),
                )
                video_segments.append(
                    {
                        "scene_id": sid,
                        "file_path": assets[clip_ast_id]["file_path"],
                        "duration_sec": round(sc_dur, 3),
                        "transition": sc.get("transition", "fade"),
                    }
                )
                cursor += sc_dur

            # Add global background music spanning total duration
            for mtr in music_tracks:
                ast = assets.get(mtr.get("asset_id"))
                if not ast:
                    continue
                conn.execute(
                    "UPDATE audio_tracks SET start_sec = 0.0, duration_sec = ? WHERE id = ?",
                    (round(cursor, 3), mtr["id"]),
                )
                audio_mix_items.append(
                    {
                        "file_path": ast["file_path"],
                        "start_sec": 0.0,
                        "duration_sec": round(cursor, 3),
                        "volume": float(mtr.get("volume") or 0.22),
                        "muted": bool(mtr.get("muted")),
                        "track_type": "music",
                    }
                )

        # Write SRT & WebVTT subtitle assets
        srt_path = proj_dir / "assets" / f"subtitles_{ctx.project_id}.srt"
        vtt_path = proj_dir / "assets" / f"subtitles_{ctx.project_id}.vtt"
        srt_path.write_text(build_srt_content(subtitle_cues), encoding="utf-8")
        vtt_path.write_text(build_vtt_content(subtitle_cues), encoding="utf-8")
        srt_ast_id = record_asset(
            project_id=ctx.project_id,
            asset_type="subtitle",
            filename=srt_path.name,
            file_path=str(srt_path),
            mime_type="application/x-subrip",
            size_bytes=srt_path.stat().st_size,
            source_provider="script_timed_subtitles",
            source_model="audio-aligned-srt-v1",
            license_name="Project Generated",
            stage_key=self.stage_key,
            agent_id=self.agent_id,
        )
        record_asset(
            project_id=ctx.project_id,
            asset_type="subtitle",
            filename=vtt_path.name,
            file_path=str(vtt_path),
            mime_type="text/vtt",
            size_bytes=vtt_path.stat().st_size,
            source_provider="script_timed_subtitles",
            source_model="audio-aligned-srt-v1",
            license_name="Project Generated",
        )

        # Render final MP4
        render_fname = f"final_{ctx.project_id}_{p['resolution']}.mp4"
        output_mp4 = proj_dir / "assets" / render_fname
        burn_subs = bool(ctx.stage_config.get("params", {}).get("burn_subtitles", True))
        t0 = time.monotonic()
        render_info = render_final_video(
            temp_dir=proj_dir / "temp" / "editor_render",
            output_mp4=output_mp4,
            video_segments=video_segments,
            audio_items=audio_mix_items,
            srt_path=srt_path,
            aspect_ratio=p["aspect_ratio"],
            resolution=p["resolution"],
            fps=int(p["fps"] or 24),
            burn_subtitles=burn_subs,
        )
        dur_ms = int((time.monotonic() - t0) * 1000)
        render_ast_id = record_asset(
            project_id=ctx.project_id,
            asset_type="render",
            filename=render_fname,
            file_path=str(output_mp4),
            mime_type="video/mp4",
            size_bytes=render_info["size_bytes"],
            source_provider="ffmpeg",
            source_model=f"libx264-{p['resolution']}",
            license_name="Project Generated",
            duration_sec=render_info["duration_sec"],
            width=render_info["width"],
            height=render_info["height"],
            stage_key=self.stage_key,
            agent_id=self.agent_id,
            duration_ms=dur_ms,
        )

        ctx.log(
            f"Assembled {len(video_segments)} scene(s), {len(subtitle_cues)} subtitle cues, and rendered {render_fname} ({render_info['duration_sec']}s)."
        )
        return AgentResult(
            output={
                "total_duration_sec": round(cursor, 2),
                "subtitle_count": len(subtitle_cues),
                "srt_asset_id": srt_ast_id,
                "render_asset_id": render_ast_id,
                "render_url": f"/media/{ctx.project_id}/{render_fname}",
            },
            provider_id="ffmpeg",
            model_name=f"libx264-{p['resolution']}",
        )


# ---------------------------------------------------------------------------
# AGENT 11: QUALITY CONTROL AGENT
# ---------------------------------------------------------------------------
class QualityControlAgent(BaseStudioAgent):
    agent_id = "quality_control"
    name = "Quality Control Agent"
    role = "Audits story consistency, character lock integrity, audio/scene sync, broken media files, subtitles, and final render."
    stage_key = "quality_control"
    stage_order = 11
    category = "qc"
    dependencies = ["editor"]
    default_system_prompt = "Audit all production artifacts and output structured warnings and actionable suggestions."
    default_params = {}

    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        with db_session() as conn:
            story = row_to_dict(
                conn.execute("SELECT * FROM stories WHERE project_id = ? ORDER BY version DESC LIMIT 1", (ctx.project_id,)).fetchone()
            )
            chars = rows_to_list(conn.execute("SELECT * FROM characters WHERE project_id = ?", (ctx.project_id,)).fetchall())
            scenes = rows_to_list(
                conn.execute("SELECT * FROM scenes WHERE project_id = ? ORDER BY order_index", (ctx.project_id,)).fetchall()
            )
            shots = rows_to_list(conn.execute("SELECT * FROM shots WHERE project_id = ?", (ctx.project_id,)).fetchall())
            assets = rows_to_list(conn.execute("SELECT * FROM assets WHERE project_id = ?", (ctx.project_id,)).fetchall())
            audio_tracks = rows_to_list(conn.execute("SELECT * FROM audio_tracks WHERE project_id = ?", (ctx.project_id,)).fetchall())
            subs = rows_to_list(
                conn.execute("SELECT * FROM subtitle_tracks WHERE project_id = ? ORDER BY start_sec", (ctx.project_id,)).fetchall()
            )

        checks: List[Dict[str, str]] = []
        warnings: List[str] = []
        errors: List[str] = []

        # 1. Story continuity
        if story and story.get("synopsis"):
            checks.append({"area": "Story Consistency", "status": "pass", "detail": "Synopsis & act structure present."})
        else:
            errors.append("Story synopsis is missing.")
            checks.append({"area": "Story Consistency", "status": "error", "detail": "Missing story outline or synopsis."})

        # 2. Character Bible
        if chars:
            missing_refs = [c["name"] for c in chars if not c.get("reference_asset_id")]
            if missing_refs:
                warnings.append(f"Characters missing reference sheets: {', '.join(missing_refs)}")
                checks.append({"area": "Character Consistency", "status": "warning", "detail": warnings[-1]})
            else:
                checks.append({"area": "Character Consistency", "status": "pass", "detail": f"All {len(chars)} characters have visual references."})
        else:
            warnings.append("No characters defined in Character Bible.")
            checks.append({"area": "Character Consistency", "status": "warning", "detail": warnings[-1]})

        # 3. Scene durations & missing shots
        bad_dur = [s["scene_code"] for s in scenes if float(s.get("duration_sec") or 0) < 1.5]
        if bad_dur:
            errors.append(f"Invalid short scene duration in {', '.join(bad_dur)}")
            checks.append({"area": "Scene Timing", "status": "error", "detail": errors[-1]})
        else:
            checks.append({"area": "Scene Timing", "status": "pass", "detail": f"{len(scenes)} scenes validated with valid durations."})

        # 4. Media file integrity check
        broken_files = []
        fallback_anim_count = 0
        for ast in assets:
            p = Path(ast["file_path"])
            if not p.exists() or p.stat().st_size == 0:
                broken_files.append(ast["filename"])
            if ast["asset_type"] == "video" and not (ast.get("metadata") or {}).get("is_generative_ai", False):
                fallback_anim_count += 1
        if broken_files:
            errors.append(f"Broken or missing media files: {', '.join(broken_files)}")
            checks.append({"area": "Media Integrity", "status": "error", "detail": errors[-1]})
        else:
            checks.append({"area": "Media Integrity", "status": "pass", "detail": f"Verified {len(assets)} generated files on disk."})

        if fallback_anim_count > 0:
            msg = f"{fallback_anim_count} clip(s) animated via FFmpeg motion fallback (Ken Burns / 2.5D parallax) rather than GPU diffusion video."
            warnings.append(msg)
            checks.append({"area": "Animation Fidelity", "status": "warning", "detail": msg})

        # 5. Subtitle overlap check
        overlaps = 0
        for i in range(1, len(subs)):
            if float(subs[i]["start_sec"]) < float(subs[i - 1]["end_sec"]) - 0.05:
                overlaps += 1
        if overlaps:
            warnings.append(f"Detected {overlaps} overlapping subtitle cue(s).")
            checks.append({"area": "Subtitles", "status": "warning", "detail": warnings[-1]})
        else:
            checks.append({"area": "Subtitles", "status": "pass", "detail": f"{len(subs)} subtitle cues aligned cleanly without overlap."})

        # 6. Render output check
        renders = [a for a in assets if a["asset_type"] == "render"]
        if renders:
            latest = renders[-1]
            info = probe_media(Path(latest["file_path"]))
            if info.get("exists") and info.get("size_bytes", 0) > 1000:
                checks.append(
                    {
                        "area": "Final Render",
                        "status": "pass",
                        "detail": f"Valid MP4 ({latest['filename']}, {info.get('duration_sec')}s, {round(info['size_bytes']/1024,1)} KB).",
                    }
                )
            else:
                errors.append("Final MP4 render appears corrupt or empty.")
                checks.append({"area": "Final Render", "status": "error", "detail": errors[-1]})
        else:
            errors.append("No rendered MP4 file found.")
            checks.append({"area": "Final Render", "status": "error", "detail": errors[-1]})

        score = max(0, 100 - len(errors) * 25 - len(warnings) * 8)
        suggestions = []
        if fallback_anim_count:
            suggestions.append("Connect local ComfyUI (Wan 2.1 / LTX-Video) or Blender in Mode B for generative/3D shot motion.")
        if any(a.get("source_provider") == "espeak_ng" for a in assets):
            suggestions.append("Install Kokoro-82M weights (~115 MB) in Provider Settings for neural CPU voice acting.")
        if not suggestions:
            suggestions.append("Production passed all checks and is ready for export.")

        ctx.log(f"Quality Control audit complete: score {score}/100 ({len(errors)} errors, {len(warnings)} warnings).")
        return AgentResult(
            output={
                "score": score,
                "passed": len(errors) == 0,
                "errors": errors,
                "warnings": warnings,
                "checks": checks,
                "suggestions": suggestions,
                "audio_track_count": len(audio_tracks),
                "shot_count": len(shots),
            },
            provider_id="local_qc_auditor",
            model_name="media-integrity-auditor-v1",
        )
