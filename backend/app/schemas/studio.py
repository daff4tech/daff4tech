from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


HardwareMode = Literal["local_low_resource", "local_gpu", "hybrid"]
AspectRatio = Literal["16:9", "9:16", "1:1"]
ResolutionPreset = Literal["480p", "720p", "1080p"]
StageStatus = Literal[
    "Pending",
    "Ready",
    "Running",
    "Waiting",
    "Completed",
    "Failed",
    "Skipped",
    "Requires Approval",
]


class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    user_idea: str = Field(..., min_length=3, max_length=5000)
    description: str = ""
    animation_style: str = "2D Stylized Cinematic"
    target_audience: str = "General Audience"
    mood: str = "Adventurous & Warm"
    language: str = "en"
    target_duration_sec: int = Field(default=24, ge=8, le=300)
    aspect_ratio: AspectRatio = "16:9"
    resolution: ResolutionPreset = "720p"
    fps: int = Field(default=24, ge=12, le=60)
    hardware_mode: HardwareMode = "local_low_resource"
    require_stage_approvals: bool = False


class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    user_idea: Optional[str] = None
    animation_style: Optional[str] = None
    target_audience: Optional[str] = None
    mood: Optional[str] = None
    language: Optional[str] = None
    target_duration_sec: Optional[int] = Field(default=None, ge=8, le=300)
    aspect_ratio: Optional[AspectRatio] = None
    resolution: Optional[ResolutionPreset] = None
    fps: Optional[int] = Field(default=None, ge=12, le=60)
    hardware_mode: Optional[HardwareMode] = None
    require_stage_approvals: Optional[bool] = None


class StoryUpdate(BaseModel):
    title: Optional[str] = None
    logline: Optional[str] = None
    synopsis: Optional[str] = None
    theme: Optional[str] = None
    conflict: Optional[str] = None
    full_narration: Optional[str] = None
    outline: Optional[List[Dict[str, Any]]] = None
    act_structure: Optional[Dict[str, Any]] = None
    approved: Optional[bool] = None


class CharacterCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    role: str = "Supporting"
    age_desc: str = ""
    appearance: str = ""
    clothing: str = ""
    color_palette: List[str] = Field(default_factory=lambda: ["#3b82f6", "#f59e0b", "#1e293b"])
    facial_features: str = ""
    proportions: str = "Stylized 1:6 head-to-body"
    personality: str = ""
    voice_profile: Dict[str, Any] = Field(default_factory=dict)
    reference_prompt: str = ""


class CharacterUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    age_desc: Optional[str] = None
    appearance: Optional[str] = None
    clothing: Optional[str] = None
    color_palette: Optional[List[str]] = None
    facial_features: Optional[str] = None
    proportions: Optional[str] = None
    personality: Optional[str] = None
    voice_profile: Optional[Dict[str, Any]] = None
    reference_prompt: Optional[str] = None
    approved: Optional[bool] = None
    locked: Optional[bool] = None


class SceneCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    location: str = "Exterior"
    time_of_day: str = "Day"
    characters_present: List[str] = Field(default_factory=list)
    narration: str = ""
    dialogue: List[Dict[str, Any]] = Field(default_factory=list)
    emotional_tone: str = "warm"
    visual_description: str = ""
    duration_sec: float = Field(default=6.0, ge=1.5, le=60.0)
    transition: str = "fade"
    audio_requirements: Dict[str, Any] = Field(default_factory=dict)


class SceneUpdate(BaseModel):
    title: Optional[str] = None
    location: Optional[str] = None
    time_of_day: Optional[str] = None
    characters_present: Optional[List[str]] = None
    narration: Optional[str] = None
    dialogue: Optional[List[Dict[str, Any]]] = None
    emotional_tone: Optional[str] = None
    visual_description: Optional[str] = None
    duration_sec: Optional[float] = Field(default=None, ge=1.5, le=60.0)
    transition: Optional[str] = None
    audio_requirements: Optional[Dict[str, Any]] = None
    approved: Optional[bool] = None
    notes: Optional[str] = None


class SceneReorderRequest(BaseModel):
    scene_ids: List[str]


class ShotUpdate(BaseModel):
    camera_angle: Optional[str] = None
    camera_movement: Optional[str] = None
    composition: Optional[str] = None
    subject: Optional[str] = None
    action: Optional[str] = None
    environment: Optional[str] = None
    duration_sec: Optional[float] = Field(default=None, ge=1.5, le=60.0)
    image_prompt: Optional[str] = None
    animation_prompt: Optional[str] = None
    motion_preset: Optional[str] = None
    sound_requirements: Optional[str] = None
    approved: Optional[bool] = None


class AgentConfigUpdate(BaseModel):
    provider_id: Optional[str] = None
    model_name: Optional[str] = None
    system_prompt: Optional[str] = None
    params: Optional[Dict[str, Any]] = None


class StageOutputEdit(BaseModel):
    output: Dict[str, Any]
    comment: str = "Manual studio edit"


class ApprovalRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str = ""


class ProviderConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    base_url: Optional[str] = None
    selected_model: Optional[str] = None
    api_key: Optional[str] = None
    extra_secret: Optional[str] = None
    config: Optional[Dict[str, Any]] = None


class TimelineAudioTrackUpdate(BaseModel):
    start_sec: Optional[float] = Field(default=None, ge=0.0)
    duration_sec: Optional[float] = Field(default=None, ge=0.1)
    trim_start_sec: Optional[float] = Field(default=None, ge=0.0)
    volume: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    fade_in_sec: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    fade_out_sec: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    muted: Optional[bool] = None
    visible: Optional[bool] = None


class TimelineVideoTrackUpdate(BaseModel):
    duration_sec: Optional[float] = Field(default=None, ge=1.0, le=60.0)
    trim_start_sec: Optional[float] = Field(default=None, ge=0.0)
    transition: Optional[str] = None
    muted: Optional[bool] = None
    visible: Optional[bool] = None


class SubtitleUpdate(BaseModel):
    start_sec: Optional[float] = Field(default=None, ge=0.0)
    end_sec: Optional[float] = Field(default=None, ge=0.1)
    speaker: Optional[str] = None
    text_content: Optional[str] = None
    visible: Optional[bool] = None


class RenderRequest(BaseModel):
    preset_name: str = "720p_16x9"
    aspect_ratio: AspectRatio = "16:9"
    resolution: ResolutionPreset = "720p"
    fps: int = Field(default=24, ge=12, le=60)
    burn_subtitles: bool = True
    music_volume: float = Field(default=0.22, ge=0.0, le=1.0)
    sfx_volume: float = Field(default=0.55, ge=0.0, le=1.0)
    voice_volume: float = Field(default=1.0, ge=0.0, le=2.0)
