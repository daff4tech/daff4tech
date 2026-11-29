from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..db.database import db_session, new_id, row_to_dict, utc_now


@dataclass
class AgentExecutionContext:
    project_id: str
    project: Dict[str, Any]
    stage_config: Dict[str, Any]
    logs: List[str] = field(default_factory=list)

    def log(self, msg: str) -> None:
        ts = utc_now().split("T")[1][:8]
        self.logs.append(f"[{ts}] {msg}")


@dataclass
class AgentResult:
    output: Dict[str, Any]
    provider_id: str
    model_name: str
    tokens_used: int = 0
    resource_notes: str = ""


class BaseStudioAgent(ABC):
    agent_id: str
    name: str
    role: str
    stage_key: str
    stage_order: int
    category: str  # text | image | video | speech | audio | subtitle | qc
    dependencies: List[str]
    default_system_prompt: str
    default_params: Dict[str, Any]

    def build_input_snapshot(self, project_id: str) -> Dict[str, Any]:
        with db_session() as conn:
            proj = row_to_dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
            story = row_to_dict(
                conn.execute("SELECT * FROM stories WHERE project_id = ? ORDER BY version DESC LIMIT 1", (project_id,)).fetchone()
            )
            chars = conn.execute("SELECT id, name, role, locked, approved FROM characters WHERE project_id = ?", (project_id,)).fetchall()
            scenes = conn.execute(
                "SELECT id, scene_code, title, duration_sec FROM scenes WHERE project_id = ? ORDER BY order_index",
                (project_id,),
            ).fetchall()
        return {
            "project_title": proj["title"] if proj else "",
            "user_idea": proj["user_idea"] if proj else "",
            "hardware_mode": proj["hardware_mode"] if proj else "local_low_resource",
            "has_story": bool(story),
            "character_count": len(chars),
            "scene_count": len(scenes),
        }

    @abstractmethod
    async def execute(self, ctx: AgentExecutionContext) -> AgentResult:
        ...


def record_asset(
    project_id: str,
    asset_type: str,
    filename: str,
    file_path: str,
    mime_type: str,
    size_bytes: int,
    source_provider: str,
    source_model: str,
    prompt: str = "",
    license_name: str = "Project Generated",
    source_url: str = "",
    scene_id: Optional[str] = None,
    shot_id: Optional[str] = None,
    character_id: Optional[str] = None,
    duration_sec: Optional[float] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    metadata: Optional[Dict[str, Any]] = None,
    stage_key: str = "",
    agent_id: str = "",
    duration_ms: int = 0,
) -> str:
    import json

    asset_id = new_id("ast")
    url_path = f"/media/{project_id}/{filename}"
    now = utc_now()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO assets (
                id, project_id, scene_id, shot_id, character_id, asset_type,
                filename, file_path, url_path, mime_type, size_bytes,
                duration_sec, width, height, source_provider, source_model,
                prompt, license_name, source_url, metadata_json, version, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                asset_id,
                project_id,
                scene_id,
                shot_id,
                character_id,
                asset_type,
                filename,
                file_path,
                url_path,
                mime_type,
                size_bytes,
                duration_sec,
                width,
                height,
                source_provider,
                source_model,
                prompt,
                license_name,
                source_url,
                json.dumps(metadata or {}),
                now,
            ),
        )
        if stage_key:
            conn.execute(
                """
                INSERT INTO generation_history (
                    id, project_id, stage_key, agent_id, asset_id, provider_id,
                    model_name, prompt, params_json, status, duration_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?)
                """,
                (
                    new_id("hist"),
                    project_id,
                    stage_key,
                    agent_id,
                    asset_id,
                    source_provider,
                    source_model,
                    prompt,
                    json.dumps(metadata or {}),
                    duration_ms,
                    now,
                ),
            )
    return asset_id
