import hashlib
import math
import time
import wave
from pathlib import Path
from typing import Optional

import httpx
import numpy as np

from ..config import get_secret
from .base import AudioGenerationResult, AudioProvider, ProviderDescriptor, ProviderTestResult


class LocalAudioSynthProvider(AudioProvider):
    """
    Built-in $0 offline procedural audio synthesizer (NumPy + WAV).
    Generates ambient beds, foley SFX (whoosh, wind, chime, impact), and
    mood-reactive harmonic background music stems with CC0 / MIT provenance.
    """

    descriptor = ProviderDescriptor(
        provider_id="local_audio_synth",
        category="audio",
        display_name="Local Procedural DSP Audio & Score Synth (Built-In)",
        tier=1,
        free_status="100% Free Built-In Offline (CC0 Output)",
        license="MIT / CC0 Generated Audio",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="internal://audio-synth",
        models=["procedural-dsp-audio-v1"],
        default_model="procedural-dsp-audio-v1",
        capabilities=["sfx", "ambience", "music", "offline"],
        limitations="Synthesized DSP textures & harmonic pads rather than acoustic studio instruments.",
        default_enabled=True,
        verification_status="Tested",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        return ProviderTestResult(
            ok=True,
            status="online",
            message="Procedural NumPy DSP audio & score synthesizer ready (0 GPU / offline)",
            models=["procedural-dsp-audio-v1"],
            latency_ms=1,
        )

    async def generate_audio(
        self,
        prompt: str,
        output_path: Path,
        kind: str = "sfx",
        mood: str = "warm",
        duration_sec: float = 5.0,
        model: str = "",
    ) -> AudioGenerationResult:
        sr = 22050
        dur = max(1.0, min(120.0, float(duration_sec)))
        n = int(sr * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float64)
        seed = int(hashlib.sha256(f"{prompt}:{mood}:{kind}".encode("utf-8")).hexdigest()[:8], 16)
        rng = np.random.default_rng(seed)

        if kind == "music":
            sig = self._synth_music(t, sr, dur, mood, rng)
        elif kind == "ambience":
            sig = self._synth_ambience(t, sr, dur, prompt, rng)
        else:
            sig = self._synth_sfx(t, sr, dur, prompt, rng)

        # Normalize gently and apply clean fade-in/out
        fade_n = min(n // 10, int(sr * 0.25))
        if fade_n > 1:
            sig[:fade_n] *= np.linspace(0.0, 1.0, fade_n)
            sig[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)
        peak = float(np.max(np.abs(sig))) or 1.0
        target_amp = 0.42 if kind == "music" else (0.35 if kind == "ambience" else 0.65)
        pcm = np.clip((sig / peak) * target_amp * 32767.0, -32767, 32767).astype(np.int16)

        wav_path = output_path.with_suffix(".wav")
        wav_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

        return AudioGenerationResult(
            file_path=wav_path,
            duration_sec=round(n / float(sr), 3),
            provider_id=self.descriptor.provider_id,
            model_name="procedural-dsp-audio-v1",
            license_name="CC0 1.0 (Local Procedural Synth)",
            source_url="internal://audio-synth",
            attribution="AI Animation Studio Local DSP Synth",
        )

    def _synth_music(self, t: np.ndarray, sr: int, dur: float, mood: str, rng: np.random.Generator) -> np.ndarray:
        m = (mood or "warm").lower()
        if "tense" in m or "dark" in m:
            chords = [(220.0, 261.63, 329.63), (196.0, 233.08, 293.66), (174.61, 207.65, 261.63), (164.81, 196.0, 246.94)]
            tempo = 2.0
        elif "myster" in m:
            chords = [(220.0, 261.63, 329.63), (246.94, 293.66, 369.99), (207.65, 246.94, 329.63), (196.0, 246.94, 293.66)]
            tempo = 1.4
        elif "epic" in m:
            chords = [(196.0, 246.94, 293.66), (220.0, 261.63, 329.63), (261.63, 329.63, 392.0), (293.66, 369.99, 440.0)]
            tempo = 1.8
        else:  # warm / playful
            chords = [(261.63, 329.63, 392.0), (220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66)]
            tempo = 1.5

        sig = np.zeros_like(t)
        bar_len = max(2.0, dur / len(chords))
        for i, triad in enumerate(chords):
            mask = (t >= i * bar_len) & (t < (i + 1) * bar_len + 0.15)
            lt = t[mask] - i * bar_len
            env = np.sin(np.pi * np.clip(lt / bar_len, 0.0, 1.0)) ** 0.7
            pad = (
                0.5 * np.sin(2 * np.pi * (triad[0] * 0.5) * lt)
                + 0.35 * np.sin(2 * np.pi * triad[0] * lt)
                + 0.28 * np.sin(2 * np.pi * triad[1] * lt)
                + 0.22 * np.sin(2 * np.pi * triad[2] * lt)
            )
            # Gentle arpeggio sparkle
            arp_idx = ((lt * tempo * 2).astype(int)) % 3
            arp_freq = np.where(arp_idx == 0, triad[0] * 2, np.where(arp_idx == 1, triad[1] * 2, triad[2] * 2))
            arp_phase = np.cumsum(2 * np.pi * arp_freq / sr)
            arp_env = np.exp(-((lt * tempo * 2) % 1.0) * 4.5)
            sig[mask] += env * (pad + 0.25 * arp_env * np.sin(arp_phase))
        return sig

    def _synth_ambience(self, t: np.ndarray, sr: int, dur: float, prompt: str, rng: np.random.Generator) -> np.ndarray:
        noise = rng.normal(0.0, 1.0, size=len(t))
        # Brown/pink low-pass smoothing via cumulative moving window
        kernel_size = 18 if "wind" in prompt.lower() or "rain" in prompt.lower() else 10
        kernel = np.ones(kernel_size) / kernel_size
        smooth = np.convolve(noise, kernel, mode="same")
        lfo = 0.55 + 0.45 * np.sin(2 * np.pi * 0.22 * t)
        drone = 0.18 * np.sin(2 * np.pi * 110.0 * t) + 0.10 * np.sin(2 * np.pi * 165.0 * t)
        return smooth * lfo + drone

    def _synth_sfx(self, t: np.ndarray, sr: int, dur: float, prompt: str, rng: np.random.Generator) -> np.ndarray:
        p = prompt.lower()
        if "chime" in p or "sparkle" in p or "bell" in p or "crystal" in p:
            freqs = [523.25, 659.25, 783.99, 1046.5]
            sig = np.zeros_like(t)
            for idx, f in enumerate(freqs):
                offset = idx * 0.25
                m = t >= offset
                lt = t[m] - offset
                sig[m] += np.exp(-lt * 2.8) * np.sin(2 * np.pi * f * lt)
            return sig
        if "impact" in p or "thud" in p or "thunder" in p:
            freq_sweep = 120.0 * np.exp(-t * 3.5) + 38.0
            phase = np.cumsum(2 * np.pi * freq_sweep / sr)
            rumble = np.convolve(rng.normal(0, 0.5, len(t)), np.ones(14) / 14, mode="same")
            return np.exp(-t * 1.8) * (np.sin(phase) + 0.6 * rumble)
        # Default wind/whoosh + subtle chime
        noise = np.convolve(rng.normal(0, 1.0, len(t)), np.ones(12) / 12, mode="same")
        whoosh_env = np.sin(np.pi * np.clip(t / max(0.5, dur), 0, 1)) ** 1.5
        chime = 0.25 * np.exp(-t * 1.4) * np.sin(2 * np.pi * 587.33 * t)
        return noise * whoosh_env + chime


class FreesoundAudioProvider(AudioProvider):
    descriptor = ProviderDescriptor(
        provider_id="freesound_api",
        category="audio",
        display_name="Freesound.org CC Sound Library",
        tier=2,
        free_status="Official Free API Tier (~2,000 req/day, CC attribution tracked)",
        license="Mixed Creative Commons per clip (CC0 / CC-BY / CC-BY-NC)",
        requires_api_key=True,
        env_key_names=["FREESOUND_API_KEY"],
        default_base_url="https://freesound.org/apiv2",
        models=["freesound-search-v2"],
        default_model="freesound-search-v2",
        capabilities=["sfx", "ambience", "music", "license_metadata"],
        limitations="Requires Freesound API token; clips carry per-sound CC licenses requiring attribution.",
        default_enabled=False,
        verification_status="Unverified",
    )

    def is_configured(self, base_url: str = "") -> bool:
        return bool(get_secret("FREESOUND_API_KEY"))

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        key = get_secret("FREESOUND_API_KEY")
        if not key:
            return ProviderTestResult(False, "missing_key", "FREESOUND_API_KEY is not configured")
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(f"{url}/search/text/", params={"query": "wind", "page_size": 1, "token": key})
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}", latency_ms=ms)
                return ProviderTestResult(True, "online", "Freesound API verified", ["freesound-search-v2"], ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"Network check failed: {exc}")

    async def generate_audio(
        self,
        prompt: str,
        output_path: Path,
        kind: str = "sfx",
        mood: str = "warm",
        duration_sec: float = 5.0,
        model: str = "",
    ) -> AudioGenerationResult:
        key = get_secret("FREESOUND_API_KEY")
        if not key:
            raise RuntimeError("FREESOUND_API_KEY missing")
        url = self.descriptor.default_base_url.rstrip("/")
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.get(
                f"{url}/search/text/",
                params={
                    "query": prompt,
                    "fields": "id,name,username,license,url,duration,previews",
                    "filter": "license:\"Creative Commons 0\" OR license:\"Attribution\"",
                    "page_size": 3,
                    "token": key,
                },
            )
            r.raise_for_status()
            results = r.json().get("results", [])
            if not results:
                raise RuntimeError(f"No CC0/CC-BY Freesound results for '{prompt}'")
            item = results[0]
            preview_url = item.get("previews", {}).get("preview-hq-mp3") or item.get("previews", {}).get("preview-lq-mp3")
            if not preview_url:
                raise RuntimeError("Freesound item missing preview URL")
            audio_resp = await client.get(preview_url)
            audio_resp.raise_for_status()
            mp3_path = output_path.with_suffix(".mp3")
            mp3_path.parent.mkdir(parents=True, exist_ok=True)
            mp3_path.write_bytes(audio_resp.content)
        return AudioGenerationResult(
            file_path=mp3_path,
            duration_sec=float(item.get("duration") or duration_sec),
            provider_id=self.descriptor.provider_id,
            model_name="freesound-v2",
            license_name=str(item.get("license") or "Creative Commons"),
            source_url=str(item.get("url") or ""),
            attribution=f"{item.get('name')} by {item.get('username')} (Freesound)",
        )
