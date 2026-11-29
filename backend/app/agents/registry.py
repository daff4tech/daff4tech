import json
from typing import Dict, List

from ..db.database import db_session, new_id
from .base import BaseStudioAgent
from .pipeline_agents import (
    AnimationAgent,
    CharacterDesignerAgent,
    CreativeDirectorAgent,
    EditorAgent,
    QualityControlAgent,
    ScriptBreakdownAgent,
    SoundDesignerAgent,
    StoryboardArtistAgent,
    StoryWriterAgent,
    VisualGenerationAgent,
    VoiceActorAgent,
)

PIPELINE_AGENTS: List[BaseStudioAgent] = [
    CreativeDirectorAgent(),
    StoryWriterAgent(),
    ScriptBreakdownAgent(),
    CharacterDesignerAgent(),
    StoryboardArtistAgent(),
    VisualGenerationAgent(),
    AnimationAgent(),
    VoiceActorAgent(),
    SoundDesignerAgent(),
    EditorAgent(),
    QualityControlAgent(),
]

AGENTS_BY_STAGE: Dict[str, BaseStudioAgent] = {a.stage_key: a for a in PIPELINE_AGENTS}


def initialize_project_agents(project_id: str) -> None:
    with db_session() as conn:
        for ag in PIPELINE_AGENTS:
            existing = conn.execute(
                "SELECT id FROM agent_runs WHERE project_id = ? AND stage_key = ?",
                (project_id, ag.stage_key),
            ).fetchone()
            if existing is None:
                status = "Ready" if not ag.dependencies else "Pending"
                conn.execute(
                    """
                    INSERT INTO agent_runs (
                        id, project_id, agent_id, agent_name, role, stage_key, stage_order,
                        dependencies_json, system_prompt, status, params_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id("run"),
                        project_id,
                        ag.agent_id,
                        ag.name,
                        ag.role,
                        ag.stage_key,
                        ag.stage_order,
                        json.dumps(ag.dependencies),
                        ag.default_system_prompt,
                        status,
                        json.dumps(ag.default_params),
                    ),
                )
