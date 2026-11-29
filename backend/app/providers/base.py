from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ProviderTestResult:
    ok: bool
    status: str  # "online" | "offline" | "missing_key" | "error" | "unavailable"
    message: str
    models: List[str] = field(default_factory=list)
    latency_ms: int = 0


@dataclass
class ProviderDescriptor:
    provider_id: str
    category: str  # text | image | video | speech | audio | subtitle
    display_name: str
    tier: int  # 1=local/free, 2=official free API, 3=community/caveats, 4=optional
    free_status: str
    license: str
    requires_api_key: bool
    env_key_names: List[str]
    default_base_url: str
    models: List[str]
    default_model: str
    capabilities: List[str]
    limitations: str
    default_enabled: bool = True
    verification_status: str = "Unverified"  # Tested | Unverified | Unavailable


@dataclass
class TextGenerationResult:
    text: str
    provider_id: str
    model_name: str
    tokens_used: int = 0
    is_fallback: bool = False
    raw_json: Optional[Dict[str, Any]] = None


@dataclass
class ImageGenerationResult:
    file_path: Path
    width: int
    height: int
    provider_id: str
    model_name: str
    prompt: str
    license_name: str = "Project Generated"
    bg_layer_path: Optional[Path] = None
    fg_layer_path: Optional[Path] = None
    is_fallback: bool = False


@dataclass
class VideoGenerationResult:
    file_path: Path
    width: int
    height: int
    duration_sec: float
    fps: int
    provider_id: str
    model_name: str
    motion_mode: str
    is_generative_ai: bool
    license_name: str = "Project Generated"


@dataclass
class SpeechGenerationResult:
    file_path: Path
    duration_sec: float
    sample_rate: int
    provider_id: str
    model_name: str
    voice_id: str
    license_name: str = "Project Generated"


@dataclass
class AudioGenerationResult:
    file_path: Path
    duration_sec: float
    provider_id: str
    model_name: str
    license_name: str
    source_url: str = ""
    attribution: str = ""


class BaseProvider(ABC):
    descriptor: ProviderDescriptor

    @abstractmethod
    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        ...

    def is_configured(self, base_url: str = "") -> bool:
        return True


class TextProvider(BaseProvider):
    @abstractmethod
    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = "",
        base_url: str = "",
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 2000,
        context: Optional[Dict[str, Any]] = None,
    ) -> TextGenerationResult:
        ...


class ImageProvider(BaseProvider):
    @abstractmethod
    async def generate_image(
        self,
        prompt: str,
        output_path: Path,
        width: int = 1280,
        height: int = 720,
        model: str = "",
        base_url: str = "",
        reference_image_path: Optional[Path] = None,
        style: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ImageGenerationResult:
        ...


class VideoProvider(BaseProvider):
    @abstractmethod
    async def generate_video(
        self,
        image_path: Path,
        output_path: Path,
        duration_sec: float = 6.0,
        fps: int = 24,
        width: int = 1280,
        height: int = 720,
        motion_preset: str = "ken_burns_in",
        prompt: str = "",
        model: str = "",
        base_url: str = "",
        bg_layer_path: Optional[Path] = None,
        fg_layer_path: Optional[Path] = None,
    ) -> VideoGenerationResult:
        ...


class SpeechProvider(BaseProvider):
    @abstractmethod
    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_id: str = "default",
        language: str = "en",
        speed: float = 1.0,
        pitch: int = 50,
        model: str = "",
    ) -> SpeechGenerationResult:
        ...

    def list_voices(self) -> List[Dict[str, str]]:
        return [{"id": "default", "label": "Default Voice", "gender": "neutral", "language": "en"}]


class AudioProvider(BaseProvider):
    @abstractmethod
    async def generate_audio(
        self,
        prompt: str,
        output_path: Path,
        kind: str = "sfx",  # sfx | ambience | music
        mood: str = "warm",
        duration_sec: float = 5.0,
        model: str = "",
    ) -> AudioGenerationResult:
        ...
