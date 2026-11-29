import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from ..config import DB_PATH, ensure_directories

_DB_LOCK = threading.RLock()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:12]
    return f"{prefix}_{uid}" if prefix else uid


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    ensure_directories()
    target = db_path or DB_PATH
    conn = sqlite3.connect(str(target), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session(db_path: Optional[Path] = None) -> Generator[sqlite3.Connection, None, None]:
    with _DB_LOCK:
        conn = get_connection(db_path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                user_idea TEXT NOT NULL,
                animation_style TEXT DEFAULT '2D Stylized Cinematic',
                target_audience TEXT DEFAULT 'General Audience',
                mood TEXT DEFAULT 'Adventurous & Warm',
                language TEXT DEFAULT 'en',
                target_duration_sec INTEGER DEFAULT 24,
                aspect_ratio TEXT DEFAULT '16:9',
                resolution TEXT DEFAULT '720p',
                fps INTEGER DEFAULT 24,
                hardware_mode TEXT DEFAULT 'local_low_resource',
                status TEXT DEFAULT 'idle',
                current_stage TEXT DEFAULT 'creative_director',
                require_stage_approvals INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS stories (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                version INTEGER DEFAULT 1,
                title TEXT NOT NULL,
                logline TEXT DEFAULT '',
                synopsis TEXT DEFAULT '',
                theme TEXT DEFAULT '',
                conflict TEXT DEFAULT '',
                act_structure_json TEXT DEFAULT '{}',
                outline_json TEXT DEFAULT '[]',
                full_narration TEXT DEFAULT '',
                alt_versions_json TEXT DEFAULT '[]',
                creative_brief_json TEXT DEFAULT '{}',
                approved INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS characters (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                role TEXT DEFAULT 'Protagonist',
                age_desc TEXT DEFAULT '',
                appearance TEXT DEFAULT '',
                clothing TEXT DEFAULT '',
                color_palette_json TEXT DEFAULT '[]',
                facial_features TEXT DEFAULT '',
                proportions TEXT DEFAULT '',
                personality TEXT DEFAULT '',
                voice_profile_json TEXT DEFAULT '{}',
                reference_prompt TEXT DEFAULT '',
                reference_asset_id TEXT,
                approved INTEGER DEFAULT 0,
                locked INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS scenes (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                order_index INTEGER NOT NULL,
                scene_code TEXT NOT NULL,
                title TEXT NOT NULL,
                location TEXT DEFAULT '',
                time_of_day TEXT DEFAULT 'Day',
                characters_present_json TEXT DEFAULT '[]',
                narration TEXT DEFAULT '',
                dialogue_json TEXT DEFAULT '[]',
                emotional_tone TEXT DEFAULT 'warm',
                visual_description TEXT DEFAULT '',
                duration_sec REAL DEFAULT 6.0,
                transition TEXT DEFAULT 'fade',
                audio_requirements_json TEXT DEFAULT '{}',
                status TEXT DEFAULT 'Pending',
                approved INTEGER DEFAULT 0,
                notes TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS shots (
                id TEXT PRIMARY KEY,
                scene_id TEXT NOT NULL REFERENCES scenes(id) ON DELETE CASCADE,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                order_index INTEGER NOT NULL,
                shot_code TEXT NOT NULL,
                camera_angle TEXT DEFAULT 'Eye Level',
                camera_movement TEXT DEFAULT 'Slow Push In',
                composition TEXT DEFAULT 'Rule of Thirds',
                subject TEXT DEFAULT '',
                action TEXT DEFAULT '',
                environment TEXT DEFAULT '',
                duration_sec REAL DEFAULT 6.0,
                image_prompt TEXT DEFAULT '',
                animation_prompt TEXT DEFAULT '',
                motion_preset TEXT DEFAULT 'parallax_25d',
                sound_requirements TEXT DEFAULT '',
                storyboard_asset_id TEXT,
                visual_asset_id TEXT,
                bg_layer_asset_id TEXT,
                fg_layer_asset_id TEXT,
                animation_asset_id TEXT,
                status TEXT DEFAULT 'Pending',
                approved INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS assets (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                scene_id TEXT,
                shot_id TEXT,
                character_id TEXT,
                asset_type TEXT NOT NULL,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                url_path TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER DEFAULT 0,
                duration_sec REAL,
                width INTEGER,
                height INTEGER,
                source_provider TEXT DEFAULT 'local',
                source_model TEXT DEFAULT '',
                prompt TEXT DEFAULT '',
                license_name TEXT DEFAULT 'Project Generated',
                source_url TEXT DEFAULT '',
                metadata_json TEXT DEFAULT '{}',
                version INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
                status TEXT DEFAULT 'idle',
                active_stage TEXT,
                pause_requested INTEGER DEFAULT 0,
                cancel_requested INTEGER DEFAULT 0,
                started_at TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS agent_runs (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                agent_id TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                role TEXT NOT NULL,
                stage_key TEXT NOT NULL,
                stage_order INTEGER NOT NULL,
                dependencies_json TEXT DEFAULT '[]',
                system_prompt TEXT DEFAULT '',
                status TEXT DEFAULT 'Pending',
                input_json TEXT DEFAULT '{}',
                output_json TEXT DEFAULT '{}',
                provider_id TEXT DEFAULT '',
                model_name TEXT DEFAULT '',
                params_json TEXT DEFAULT '{}',
                tokens_used INTEGER DEFAULT 0,
                duration_ms INTEGER DEFAULT 0,
                resource_notes TEXT DEFAULT '',
                logs_json TEXT DEFAULT '[]',
                error_message TEXT DEFAULT '',
                retry_count INTEGER DEFAULT 0,
                started_at TEXT,
                finished_at TEXT,
                UNIQUE(project_id, stage_key)
            );

            CREATE TABLE IF NOT EXISTS provider_configs (
                provider_id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                display_name TEXT NOT NULL,
                tier INTEGER NOT NULL,
                free_status TEXT NOT NULL,
                enabled INTEGER DEFAULT 1,
                requires_api_key INTEGER DEFAULT 0,
                base_url TEXT DEFAULT '',
                selected_model TEXT DEFAULT '',
                config_json TEXT DEFAULT '{}',
                last_test_status TEXT DEFAULT 'untested',
                last_test_message TEXT DEFAULT '',
                last_tested_at TEXT,
                verification_status TEXT DEFAULT 'Unverified'
            );

            CREATE TABLE IF NOT EXISTS video_tracks (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                scene_id TEXT NOT NULL,
                shot_id TEXT,
                asset_id TEXT,
                order_index INTEGER NOT NULL,
                start_sec REAL DEFAULT 0.0,
                duration_sec REAL DEFAULT 6.0,
                trim_start_sec REAL DEFAULT 0.0,
                trim_end_sec REAL DEFAULT 0.0,
                transition TEXT DEFAULT 'fade',
                muted INTEGER DEFAULT 0,
                visible INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS audio_tracks (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                scene_id TEXT,
                track_type TEXT NOT NULL,
                label TEXT DEFAULT '',
                asset_id TEXT,
                start_sec REAL DEFAULT 0.0,
                duration_sec REAL DEFAULT 0.0,
                trim_start_sec REAL DEFAULT 0.0,
                volume REAL DEFAULT 1.0,
                fade_in_sec REAL DEFAULT 0.0,
                fade_out_sec REAL DEFAULT 0.0,
                muted INTEGER DEFAULT 0,
                visible INTEGER DEFAULT 1,
                order_index INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS subtitle_tracks (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                scene_id TEXT,
                order_index INTEGER NOT NULL,
                start_sec REAL NOT NULL,
                end_sec REAL NOT NULL,
                speaker TEXT DEFAULT 'Narrator',
                text_content TEXT NOT NULL,
                visible INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS render_jobs (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                preset_name TEXT DEFAULT '720p_16x9',
                aspect_ratio TEXT DEFAULT '16:9',
                resolution TEXT DEFAULT '720p',
                fps INTEGER DEFAULT 24,
                burn_subtitles INTEGER DEFAULT 1,
                status TEXT DEFAULT 'pending',
                progress_pct REAL DEFAULT 0.0,
                current_step TEXT DEFAULT '',
                output_asset_id TEXT,
                srt_asset_id TEXT,
                error_message TEXT DEFAULT '',
                ffmpeg_command TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                finished_at TEXT
            );

            CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                decision TEXT NOT NULL,
                comment TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS generation_history (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                stage_key TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                asset_id TEXT,
                provider_id TEXT NOT NULL,
                model_name TEXT DEFAULT '',
                prompt TEXT DEFAULT '',
                params_json TEXT DEFAULT '{}',
                status TEXT NOT NULL,
                duration_ms INTEGER DEFAULT 0,
                error_message TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    d = dict(row)
    for key in list(d.keys()):
        if key.endswith("_json") and isinstance(d[key], str):
            try:
                d[key[:-5]] = json.loads(d[key])
            except Exception:
                d[key[:-5]] = {}
    return d


def rows_to_list(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [row_to_dict(r) for r in rows if r is not None]
