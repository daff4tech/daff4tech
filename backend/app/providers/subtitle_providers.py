from typing import Any, Dict, List

from .base import BaseProvider, ProviderDescriptor, ProviderTestResult


def format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs = ms_total // 3_600_000
    mins = (ms_total % 3_600_000) // 60_000
    secs = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def format_vtt_timestamp(seconds: float) -> str:
    return format_srt_timestamp(seconds).replace(",", ".")


def build_srt_content(cues: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for idx, cue in enumerate(cues, start=1):
        start = format_srt_timestamp(float(cue["start_sec"]))
        end = format_srt_timestamp(float(cue["end_sec"]))
        speaker = cue.get("speaker", "")
        text = str(cue.get("text_content", "")).strip()
        if not text:
            continue
        label = f"{speaker}: {text}" if speaker and speaker.lower() != "narrator" else text
        lines.append(f"{idx}\n{start} --> {end}\n{label}\n")
    return "\n".join(lines)


def build_vtt_content(cues: List[Dict[str, Any]]) -> str:
    body = ["WEBVTT\n"]
    for idx, cue in enumerate(cues, start=1):
        start = format_vtt_timestamp(float(cue["start_sec"]))
        end = format_vtt_timestamp(float(cue["end_sec"]))
        speaker = cue.get("speaker", "")
        text = str(cue.get("text_content", "")).strip()
        if not text:
            continue
        label = f"{speaker}: {text}" if speaker and speaker.lower() != "narrator" else text
        body.append(f"{idx}\n{start} --> {end}\n{label}\n")
    return "\n".join(body)


class ScriptTimedSubtitleProvider(BaseProvider):
    descriptor = ProviderDescriptor(
        provider_id="script_timed_subtitles",
        category="subtitle",
        display_name="Script & Audio-Duration Subtitle Engine (Built-In)",
        tier=1,
        free_status="100% Free Built-In Offline",
        license="MIT",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="internal://subtitles",
        models=["audio-aligned-srt-v1"],
        default_model="audio-aligned-srt-v1",
        capabilities=["srt", "vtt", "burn_in", "offline"],
        limitations="Derives cue timings directly from measured synthesized audio clips; use Whisper for unscripted voice uploads.",
        default_enabled=True,
        verification_status="Tested",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        return ProviderTestResult(True, "online", "Script-timed SRT/VTT engine ready", ["audio-aligned-srt-v1"], 1)


class FasterWhisperSubtitleProvider(BaseProvider):
    descriptor = ProviderDescriptor(
        provider_id="faster_whisper",
        category="subtitle",
        display_name="faster-whisper (Local ASR Subtitles)",
        tier=1,
        free_status="100% Free Local Self-Hosted",
        license="MIT (faster-whisper / Whisper weights)",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="local://models/whisper",
        models=["tiny", "base", "small", "large-v3"],
        default_model="base",
        capabilities=["stt", "srt", "vtt", "offline_asr"],
        limitations="Optional package (pip install faster-whisper) + model weights (142 MB–2.9 GB); CUDA for GPU or int8 on CPU.",
        default_enabled=False,
        verification_status="Unverified",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        try:
            import faster_whisper  # noqa: F401

            return ProviderTestResult(True, "online", "faster-whisper package installed", self.descriptor.models, 4)
        except ImportError:
            return ProviderTestResult(False, "unavailable", "faster-whisper not installed (optional; ScriptTimedSubtitleProvider is active)")
