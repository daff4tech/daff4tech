import ctypes
import shutil
import subprocess
import threading
import time
import wave
from pathlib import Path
from typing import Dict, List, Optional

import httpx

from ..config import MODELS_DIR
from ..services.hardware import get_ffmpeg_executable
from .base import ProviderDescriptor, ProviderTestResult, SpeechGenerationResult, SpeechProvider

_ESPEAK_LOCK = threading.Lock()


def measure_wav_duration(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return round(frames / float(rate), 3) if rate else 0.0
    except Exception:
        return 0.0


class KokoroOnnxSpeechProvider(SpeechProvider):
    descriptor = ProviderDescriptor(
        provider_id="kokoro_onnx",
        category="speech",
        display_name="Kokoro-82M (kokoro-onnx Local Neural TTS)",
        tier=1,
        free_status="100% Free Local CPU/GPU Neural TTS",
        license="Apache-2.0 (Model Weights) + MIT (kokoro-onnx)",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="local://models/kokoro",
        models=["kokoro-v1.0.int8.onnx"],
        default_model="kokoro-v1.0.int8.onnx",
        capabilities=["tts", "multi_voice", "offline_neural"],
        limitations="Requires ~115 MB model weights (kokoro-v1.0.int8.onnx + voices-v1.0.bin) downloaded from GitHub Releases; no Indonesian voice yet.",
        default_enabled=True,
        verification_status="Unverified",
    )

    def _model_paths(self) -> tuple[Path, Path]:
        base = MODELS_DIR / "kokoro"
        return base / "kokoro-v1.0.int8.onnx", base / "voices-v1.0.bin"

    def list_voices(self) -> List[Dict[str, str]]:
        return [
            {"id": "af_bella", "label": "Bella (US Female, Warm)", "gender": "feminine", "language": "en"},
            {"id": "af_sarah", "label": "Sarah (US Female, Clear)", "gender": "feminine", "language": "en"},
            {"id": "am_adam", "label": "Adam (US Male, Narrator)", "gender": "masculine", "language": "en"},
            {"id": "am_michael", "label": "Michael (US Male, Steady)", "gender": "masculine", "language": "en"},
            {"id": "bf_emma", "label": "Emma (UK Female, Crisp)", "gender": "feminine", "language": "en-GB"},
            {"id": "bm_george", "label": "George (UK Male, Classic)", "gender": "masculine", "language": "en-GB"},
        ]

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        try:
            import kokoro_onnx  # noqa: F401
        except ImportError:
            return ProviderTestResult(False, "unavailable", "kokoro-onnx package not installed")
        model_p, voices_p = self._model_paths()
        if not model_p.exists() or not voices_p.exists():
            return ProviderTestResult(
                False,
                "unavailable",
                f"Kokoro ONNX weights missing in {model_p.parent}. Click 'Download Kokoro Weights (~115 MB)' on a machine with GitHub Release access, or use eSpeak NG.",
            )
        return ProviderTestResult(True, "online", "Kokoro-82M int8 ONNX weights verified on disk", [v["id"] for v in self.list_voices()], 5)

    async def download_weights(self) -> Dict[str, str]:
        model_p, voices_p = self._model_paths()
        model_p.parent.mkdir(parents=True, exist_ok=True)
        urls = {
            model_p: "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx",
            voices_p: "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
        }
        async with httpx.AsyncClient(follow_redirects=True, timeout=180.0) as client:
            for dest, url in urls.items():
                if not dest.exists():
                    r = await client.get(url)
                    r.raise_for_status()
                    dest.write_bytes(r.content)
        return {"model": str(model_p), "voices": str(voices_p)}

    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_id: str = "af_bella",
        language: str = "en",
        speed: float = 1.0,
        pitch: int = 50,
        model: str = "",
    ) -> SpeechGenerationResult:
        import soundfile as sf
        from kokoro_onnx import Kokoro

        model_p, voices_p = self._model_paths()
        if not model_p.exists() or not voices_p.exists():
            raise RuntimeError("Kokoro-82M model weights not present locally")
        kokoro = Kokoro(str(model_p), str(voices_p))
        lang_code = "en-gb" if voice_id.startswith("b") else "en-us"
        samples, sr = kokoro.create(text, voice=voice_id or "af_bella", speed=max(0.6, min(1.6, speed)), lang=lang_code)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        wav_path = output_path.with_suffix(".wav")
        sf.write(str(wav_path), samples, sr)
        dur = measure_wav_duration(wav_path)
        return SpeechGenerationResult(
            file_path=wav_path,
            duration_sec=dur,
            sample_rate=sr,
            provider_id=self.descriptor.provider_id,
            model_name="kokoro-v1.0.int8",
            voice_id=voice_id,
            license_name="Apache-2.0 (Kokoro-82M)",
        )


class PiperTTSSpeechProvider(SpeechProvider):
    descriptor = ProviderDescriptor(
        provider_id="piper_tts",
        category="speech",
        display_name="Piper TTS (OHF-Voice/piper1-gpl)",
        tier=1,
        free_status="100% Free Local Offline Neural TTS",
        license="GPL-3.0-or-later (Engine) / Per-Voice Dataset License",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="local://models/piper",
        models=["en_US-lessac-medium.onnx"],
        default_model="en_US-lessac-medium.onnx",
        capabilities=["tts", "offline_neural", "low_cpu"],
        limitations="Requires downloading .onnx + .onnx.json voice files to models/piper/ (GPL-3.0 engine).",
        default_enabled=False,
        verification_status="Unverified",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        piper_dir = MODELS_DIR / "piper"
        onnx_files = list(piper_dir.glob("*.onnx")) if piper_dir.exists() else []
        exe = shutil.which("piper")
        if not exe and not onnx_files:
            return ProviderTestResult(False, "unavailable", f"Piper CLI and .onnx voice files not found in {piper_dir}")
        if not onnx_files:
            return ProviderTestResult(False, "unavailable", f"Piper detected, but no .onnx voice files in {piper_dir}")
        return ProviderTestResult(True, "online", f"Piper ready ({len(onnx_files)} voices)", [f.name for f in onnx_files], 3)

    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_id: str = "en_US-lessac-medium.onnx",
        language: str = "en",
        speed: float = 1.0,
        pitch: int = 50,
        model: str = "",
    ) -> SpeechGenerationResult:
        piper_dir = MODELS_DIR / "piper"
        onnx_files = list(piper_dir.glob("*.onnx")) if piper_dir.exists() else []
        if not onnx_files:
            raise RuntimeError("No Piper .onnx voice models installed in models/piper/")
        voice_file = piper_dir / (model or voice_id)
        if not voice_file.exists():
            voice_file = onnx_files[0]
        exe = shutil.which("piper")
        if not exe:
            raise RuntimeError("piper CLI executable not found on PATH")
        wav_path = output_path.with_suffix(".wav")
        wav_path.parent.mkdir(parents=True, exist_ok=True)
        res = subprocess.run(
            [exe, "--model", str(voice_file), "--output_file", str(wav_path)],
            input=text,
            text=True,
            capture_output=True,
            timeout=60,
        )
        if res.returncode != 0 or not wav_path.exists():
            raise RuntimeError(f"Piper failed: {res.stderr[:250]}")
        return SpeechGenerationResult(
            file_path=wav_path,
            duration_sec=measure_wav_duration(wav_path),
            sample_rate=22050,
            provider_id=self.descriptor.provider_id,
            model_name=voice_file.name,
            voice_id=voice_file.name,
            license_name="GPL-3.0 (Piper) / Voice Model License",
        )


class ESpeakNGSpeechProvider(SpeechProvider):
    """
    Always-available $0 offline local TTS using bundled espeakng_loader
    (libespeak-ng.so + espeak-ng-data). Zero external network calls or downloads.
    """

    descriptor = ProviderDescriptor(
        provider_id="espeak_ng",
        category="speech",
        display_name="eSpeak NG Local Offline TTS (Built-In)",
        tier=1,
        free_status="100% Free Built-In Offline (100+ Languages incl. EN & ID)",
        license="GPL-3.0",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="internal://espeak-ng",
        models=["espeak-ng-formant"],
        default_model="espeak-ng-formant",
        capabilities=["tts", "offline", "multi_voice", "pitch_control", "speed_control"],
        limitations="Formant synthesis sounds mechanical compared to neural models (Kokoro/Piper/Edge); guaranteed offline baseline.",
        default_enabled=True,
        verification_status="Tested",
    )

    def list_voices(self) -> List[Dict[str, str]]:
        return [
            {"id": "en+f3", "label": "English Female (Clear)", "gender": "feminine", "language": "en"},
            {"id": "en+m3", "label": "English Male (Warm)", "gender": "masculine", "language": "en"},
            {"id": "en+m7", "label": "English Narrator (Deep)", "gender": "masculine", "language": "en"},
            {"id": "en+f4", "label": "English Youth (Bright)", "gender": "feminine", "language": "en"},
            {"id": "id+f3", "label": "Indonesian Female", "gender": "feminine", "language": "id"},
            {"id": "id+m3", "label": "Indonesian Male", "gender": "masculine", "language": "id"},
        ]

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        try:
            import espeakng_loader

            lib_path = espeakng_loader.get_library_path()
            data_path = espeakng_loader.get_data_path()
            if not Path(lib_path).exists() or not Path(data_path).exists():
                return ProviderTestResult(False, "unavailable", "espeak-ng shared library missing")
            return ProviderTestResult(
                True,
                "online",
                "eSpeak NG local synthesizer ready (offline, 0 GPU, EN/ID supported)",
                [v["id"] for v in self.list_voices()],
                2,
            )
        except Exception as exc:
            return ProviderTestResult(False, "unavailable", str(exc))

    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_id: str = "en+f3",
        language: str = "en",
        speed: float = 1.0,
        pitch: int = 50,
        model: str = "",
    ) -> SpeechGenerationResult:
        import espeakng_loader

        clean_text = (text or "").strip() or "..."
        wav_path = output_path.with_suffix(".wav")
        wav_path.parent.mkdir(parents=True, exist_ok=True)

        chosen_voice = voice_id
        if not chosen_voice or chosen_voice == "default":
            chosen_voice = "id+f3" if str(language).lower().startswith("id") else "en+f3"
        elif str(language).lower().startswith("id") and chosen_voice.startswith("en"):
            chosen_voice = chosen_voice.replace("en", "id", 1)

        rate_wpm = int(max(95, min(260, round(165 * speed))))
        pitch_val = int(max(10, min(90, pitch)))

        with _ESPEAK_LOCK:
            lib = ctypes.CDLL(espeakng_loader.get_library_path())
            data_path = espeakng_loader.get_data_path().encode("utf-8")
            sample_rate = lib.espeak_Initialize(2, 500, data_path, 0)
            if sample_rate <= 0:
                sample_rate = 22050

            SYNTH_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p)
            chunks: List[bytes] = []

            def _cb(wav_ptr, numsamples, _events):
                if numsamples > 0 and wav_ptr:
                    arr = (ctypes.c_short * numsamples).from_address(ctypes.addressof(wav_ptr.contents))
                    chunks.append(bytes(arr))
                return 0

            cb_ref = SYNTH_CB(_cb)
            lib.espeak_SetSynthCallback(cb_ref)
            lib.espeak_SetVoiceByName(chosen_voice.encode("utf-8"))
            lib.espeak_SetParameter(1, rate_wpm, 0)  # espeakRATE
            lib.espeak_SetParameter(3, pitch_val, 0)  # espeakPITCH
            payload = clean_text.encode("utf-8")
            lib.espeak_Synth(payload, len(payload) + 1, 0, 0, 0, 1, None, None)
            lib.espeak_Synchronize()
            pcm_bytes = b"".join(chunks)

        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_bytes)

        dur = measure_wav_duration(wav_path)
        return SpeechGenerationResult(
            file_path=wav_path,
            duration_sec=dur,
            sample_rate=sample_rate,
            provider_id=self.descriptor.provider_id,
            model_name="espeak-ng-formant",
            voice_id=chosen_voice,
            license_name="GPL-3.0 (eSpeak NG)",
        )


class EdgeTTSSpeechProvider(SpeechProvider):
    descriptor = ProviderDescriptor(
        provider_id="edge_tts",
        category="speech",
        display_name="Microsoft Edge TTS (edge-tts Online Unofficial)",
        tier=3,
        free_status="Free Unofficial Online Wrapper (No API Key)",
        license="LGPL-3.0 (edge-tts) / MS Edge Online Terms Apply",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="wss://speech.platform.bing.com",
        models=["en-US-AriaNeural", "en-US-GuyNeural", "id-ID-GadisNeural", "id-ID-ArdiNeural"],
        default_model="en-US-AriaNeural",
        capabilities=["tts", "neural_online", "indonesian", "english"],
        limitations="Requires live internet to Microsoft Edge Read-Aloud endpoints; unofficial client with no SLA or commercial rights guarantee.",
        default_enabled=False,
        verification_status="Unverified",
    )

    def list_voices(self) -> List[Dict[str, str]]:
        return [
            {"id": "en-US-AriaNeural", "label": "Aria (EN-US Female Neural)", "gender": "feminine", "language": "en"},
            {"id": "en-US-GuyNeural", "label": "Guy (EN-US Male Neural)", "gender": "masculine", "language": "en"},
            {"id": "id-ID-GadisNeural", "label": "Gadis (ID-ID Female Neural)", "gender": "feminine", "language": "id"},
            {"id": "id-ID-ArdiNeural", "label": "Ardi (ID-ID Male Neural)", "gender": "masculine", "language": "id"},
        ]

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        try:
            import edge_tts

            t0 = time.monotonic()
            voices = await edge_tts.list_voices()
            ms = int((time.monotonic() - t0) * 1000)
            return ProviderTestResult(True, "online", f"Edge TTS reachable ({len(voices)} voices)", [v["id"] for v in self.list_voices()], ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"Edge TTS online endpoint unreachable: {exc}")

    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice_id: str = "en-US-AriaNeural",
        language: str = "en",
        speed: float = 1.0,
        pitch: int = 50,
        model: str = "",
    ) -> SpeechGenerationResult:
        import edge_tts

        chosen = voice_id
        if not chosen or chosen == "default" or "+" in chosen:
            chosen = "id-ID-GadisNeural" if str(language).lower().startswith("id") else "en-US-AriaNeural"
        rate_pct = int(round((speed - 1.0) * 100))
        rate_str = f"{rate_pct:+d}%"
        mp3_path = output_path.with_suffix(".mp3")
        wav_path = output_path.with_suffix(".wav")
        mp3_path.parent.mkdir(parents=True, exist_ok=True)
        comm = edge_tts.Communicate(text=text, voice=chosen, rate=rate_str)
        await comm.save(str(mp3_path))
        # Convert to normalized 22050Hz WAV for uniform FFmpeg mixing & exact duration measurement
        ffmpeg = get_ffmpeg_executable()
        subprocess.run(
            [ffmpeg, "-y", "-i", str(mp3_path), "-ar", "22050", "-ac", "1", str(wav_path)],
            capture_output=True,
            timeout=30,
        )
        dur = measure_wav_duration(wav_path)
        return SpeechGenerationResult(
            file_path=wav_path if wav_path.exists() else mp3_path,
            duration_sec=dur,
            sample_rate=22050,
            provider_id=self.descriptor.provider_id,
            model_name=chosen,
            voice_id=chosen,
            license_name="MS Edge Online Service (Personal/Non-Guaranteed)",
        )
