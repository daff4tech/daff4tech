import json
from typing import Any, Dict, List, Optional

from ..config import get_secret, mask_secret, set_secret
from ..db.database import db_session, row_to_dict, rows_to_list, utc_now
from .audio_providers import FreesoundAudioProvider, LocalAudioSynthProvider
from .base import BaseProvider, ProviderTestResult
from .image_providers import (
    AIHordeImageProvider,
    CloudflareImageProvider,
    ComfyUIImageProvider,
    LocalCanvasIllustratorProvider,
)
from .speech_providers import (
    ESpeakNGSpeechProvider,
    EdgeTTSSpeechProvider,
    KokoroOnnxSpeechProvider,
    PiperTTSSpeechProvider,
)
from .subtitle_providers import FasterWhisperSubtitleProvider, ScriptTimedSubtitleProvider
from .text_providers import (
    CloudflareTextProvider,
    GeminiFreeTextProvider,
    GroqFreeTextProvider,
    LlamaCppTextProvider,
    LocalNarrativeEngineProvider,
    OllamaTextProvider,
    OpenRouterFreeTextProvider,
)
from .video_providers import BlenderCLIProvider, ComfyUIVideoProvider, FFmpegMotionProvider


ALL_PROVIDERS: List[BaseProvider] = [
    # Text
    OllamaTextProvider(),
    LlamaCppTextProvider(),
    GeminiFreeTextProvider(),
    GroqFreeTextProvider(),
    OpenRouterFreeTextProvider(),
    CloudflareTextProvider(),
    LocalNarrativeEngineProvider(),
    # Image
    ComfyUIImageProvider(),
    CloudflareImageProvider(),
    AIHordeImageProvider(),
    LocalCanvasIllustratorProvider(),
    # Video / Animation
    ComfyUIVideoProvider(),
    BlenderCLIProvider(),
    FFmpegMotionProvider(),
    # Speech / TTS
    KokoroOnnxSpeechProvider(),
    PiperTTSSpeechProvider(),
    ESpeakNGSpeechProvider(),
    EdgeTTSSpeechProvider(),
    # Audio / SFX / Music
    LocalAudioSynthProvider(),
    FreesoundAudioProvider(),
    # Subtitles / ASR
    ScriptTimedSubtitleProvider(),
    FasterWhisperSubtitleProvider(),
]


class ProviderRegistry:
    def __init__(self) -> None:
        self._instances: Dict[str, BaseProvider] = {p.descriptor.provider_id: p for p in ALL_PROVIDERS}

    def seed_defaults(self) -> None:
        with db_session() as conn:
            for p in ALL_PROVIDERS:
                d = p.descriptor
                existing = conn.execute(
                    "SELECT provider_id FROM provider_configs WHERE provider_id = ?",
                    (d.provider_id,),
                ).fetchone()
                if existing is None:
                    conn.execute(
                        """
                        INSERT INTO provider_configs (
                            provider_id, category, display_name, tier, free_status,
                            enabled, requires_api_key, base_url, selected_model,
                            config_json, last_test_status, last_test_message, verification_status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            d.provider_id,
                            d.category,
                            d.display_name,
                            d.tier,
                            d.free_status,
                            1 if d.default_enabled else 0,
                            1 if d.requires_api_key else 0,
                            d.default_base_url,
                            d.default_model,
                            json.dumps({}),
                            "ok" if d.verification_status == "Tested" else "untested",
                            "Built-in zero-cost local engine" if d.verification_status == "Tested" else "Not tested yet",
                            d.verification_status,
                        ),
                    )

    def get_instance(self, provider_id: str) -> Optional[BaseProvider]:
        return self._instances.get(provider_id)

    def list_providers(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        self.seed_defaults()
        with db_session() as conn:
            if category:
                rows = conn.execute(
                    "SELECT * FROM provider_configs WHERE category = ? ORDER BY tier ASC, provider_id ASC",
                    (category,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM provider_configs ORDER BY category ASC, tier ASC, provider_id ASC"
                ).fetchall()
        items = rows_to_list(rows)
        enriched: List[Dict[str, Any]] = []
        for row in items:
            inst = self._instances.get(row["provider_id"])
            if not inst:
                continue
            d = inst.descriptor
            key_statuses = {}
            has_all_keys = True
            for kname in d.env_key_names:
                val = get_secret(kname)
                key_statuses[kname] = {"configured": bool(val), "masked": mask_secret(val)}
                if d.requires_api_key and not val:
                    has_all_keys = False
            first_key = d.env_key_names[0] if len(d.env_key_names) >= 1 else None
            second_key = d.env_key_names[1] if len(d.env_key_names) >= 2 else None
            first_masked = key_statuses[first_key]["masked"] if first_key and first_key in key_statuses else ""
            second_conf = key_statuses[second_key]["configured"] if second_key and second_key in key_statuses else False
            is_local = 1 if (d.tier == 1 and d.provider_id not in {"ai_horde", "edge_tts"}) else 0
            enriched.append(
                {
                    **row,
                    "tier_label": f"Tier {d.tier}",
                    "is_local": is_local,
                    "enabled": bool(row["enabled"]),
                    "requires_api_key": bool(row["requires_api_key"]),
                    "license": d.license,
                    "license_summary": d.license,
                    "free_limit_note": f"{d.free_status} — {d.limitations}",
                    "models": d.models,
                    "default_model": d.default_model,
                    "capabilities": d.capabilities,
                    "limitations": d.limitations,
                    "env_key_names": d.env_key_names,
                    "key_statuses": key_statuses,
                    "has_api_key": has_all_keys if d.requires_api_key else True,
                    "api_key_masked": first_masked,
                    "has_extra_secret": second_conf,
                }
            )
        return enriched

    def get_provider_config(self, provider_id: str) -> Optional[Dict[str, Any]]:
        for p in self.list_providers():
            if p["provider_id"] == provider_id:
                return p
        return None

    def update_provider_config(
        self,
        provider_id: str,
        enabled: Optional[bool] = None,
        base_url: Optional[str] = None,
        selected_model: Optional[str] = None,
        api_key: Optional[str] = None,
        extra_secret: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self.seed_defaults()
        inst = self._instances.get(provider_id)
        if not inst:
            raise KeyError(f"Unknown provider: {provider_id}")
        d = inst.descriptor

        # Store secrets securely outside DB responses
        if api_key is not None and len(d.env_key_names) >= 1:
            set_secret(d.env_key_names[0], api_key)
        if extra_secret is not None and len(d.env_key_names) >= 2:
            set_secret(d.env_key_names[1], extra_secret)

        with db_session() as conn:
            row = row_to_dict(
                conn.execute("SELECT * FROM provider_configs WHERE provider_id = ?", (provider_id,)).fetchone()
            )
            if not row:
                raise KeyError(provider_id)
            new_enabled = row["enabled"] if enabled is None else (1 if enabled else 0)
            new_base = row["base_url"] if base_url is None else base_url.strip()
            new_model = row["selected_model"] if selected_model is None else selected_model.strip()
            new_cfg = row.get("config", {}) if config is None else config
            conn.execute(
                """
                UPDATE provider_configs
                SET enabled = ?, base_url = ?, selected_model = ?, config_json = ?
                WHERE provider_id = ?
                """,
                (new_enabled, new_base, new_model, json.dumps(new_cfg), provider_id),
            )
        return self.get_provider_config(provider_id)  # type: ignore

    async def test_provider(self, provider_id: str) -> Dict[str, Any]:
        self.seed_defaults()
        inst = self._instances.get(provider_id)
        cfg = self.get_provider_config(provider_id)
        if not inst or not cfg:
            raise KeyError(f"Unknown provider: {provider_id}")

        res: ProviderTestResult = await inst.test_connection(
            base_url=cfg.get("base_url", ""),
            selected_model=cfg.get("selected_model", ""),
        )
        ver_status = "Tested" if res.ok else ("Unavailable" if res.status in {"unavailable", "offline", "missing_key"} else "Unverified")
        db_test_status = "ok" if res.ok else res.status
        with db_session() as conn:
            conn.execute(
                """
                UPDATE provider_configs
                SET last_test_status = ?, last_test_message = ?, last_tested_at = ?, verification_status = ?
                WHERE provider_id = ?
                """,
                (db_test_status, res.message, utc_now(), ver_status, provider_id),
            )
        return {
            "provider_id": provider_id,
            "ok": res.ok,
            "status": res.status,
            "message": res.message,
            "models": res.models,
            "latency_ms": res.latency_ms,
            "verification_status": ver_status,
        }

    def ordered_candidates(self, category: str, hardware_mode: str, preferred_id: Optional[str] = None) -> List[str]:
        providers = [p for p in self.list_providers(category) if p["enabled"]]
        # Prioritize user explicit selection first if enabled
        ordered: List[str] = []
        if preferred_id and any(p["provider_id"] == preferred_id for p in providers):
            ordered.append(preferred_id)

        # Hardware-aware priority ordering
        if category == "text":
            mode_order = {
                "local_low_resource": ["ollama", "llama_cpp", "local_narrative_engine"],
                "local_gpu": ["ollama", "llama_cpp", "gemini_free", "groq_free", "local_narrative_engine"],
                "hybrid": ["gemini_free", "groq_free", "openrouter_free", "cloudflare_ai_text", "ollama", "local_narrative_engine"],
            }.get(hardware_mode, ["local_narrative_engine"])
        elif category == "image":
            mode_order = {
                "local_low_resource": ["local_canvas_illustrator", "ai_horde"],
                "local_gpu": ["comfyui", "local_canvas_illustrator"],
                "hybrid": ["cloudflare_ai_image", "comfyui", "ai_horde", "local_canvas_illustrator"],
            }.get(hardware_mode, ["local_canvas_illustrator"])
        elif category == "video":
            mode_order = {
                "local_low_resource": ["ffmpeg_motion"],
                "local_gpu": ["comfyui_video", "blender_cli", "ffmpeg_motion"],
                "hybrid": ["blender_cli", "ffmpeg_motion"],
            }.get(hardware_mode, ["ffmpeg_motion"])
        elif category == "speech":
            mode_order = {
                "local_low_resource": ["kokoro_onnx", "piper_tts", "espeak_ng", "edge_tts"],
                "local_gpu": ["kokoro_onnx", "piper_tts", "espeak_ng", "edge_tts"],
                "hybrid": ["edge_tts", "kokoro_onnx", "espeak_ng"],
            }.get(hardware_mode, ["espeak_ng"])
        elif category == "audio":
            mode_order = {
                "local_low_resource": ["local_audio_synth"],
                "local_gpu": ["local_audio_synth", "freesound_api"],
                "hybrid": ["freesound_api", "local_audio_synth"],
            }.get(hardware_mode, ["local_audio_synth"])
        else:
            mode_order = ["script_timed_subtitles", "faster_whisper"]

        enabled_ids = {p["provider_id"] for p in providers}
        for pid in mode_order:
            if pid in enabled_ids and pid not in ordered:
                ordered.append(pid)
        for p in providers:
            if p["provider_id"] not in ordered:
                ordered.append(p["provider_id"])
        return ordered


provider_registry = ProviderRegistry()
