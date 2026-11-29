# Zero-Cost Free Stack Guide

**Verified:** `2026-11-29` · **Target Cost:** `$0.00`

This document defines the exact, verified **$0 operating paths** supported by AI Animation Studio across different user hardware setups, along with honest limitations.

---

## 1. Path A — Zero-Hardware / CPU-Only Offline Stack (Default Built-In)

**Hardware required:** Any 64-bit Linux/macOS/Windows machine with 2+ CPU cores, 2–4 GB RAM, **no GPU**, **no API keys**, and **no internet required**.

| Stage | Engine Used | License | How It Works at $0 | Limitation |
| --- | --- | --- | --- | --- |
| Story, Script, Breakdown, QC | `local_narrative_engine` | MIT | Structured beat-sheet, character bible & cinematography planner | Template/rule-driven prose instead of generative LLM |
| Character Sheet & Storyboard | `layered-vector-illustrator-v1` (Pillow) | MIT / HPND | Draws palette sheets, framing cards, sky/terrain/character RGBA layers | Stylized 2D geometric/vector aesthetic, not diffusion photorealism |
| Animation / Motion | `ffmpeg_motion` (FFmpeg 9.0.2) | GPL-3.0 (static) / LGPL-2.1+ | Real H.264 MP4 clips via Ken Burns, pan, zoom, and 2.5D layer parallax | Camera & layer motion over 2D layers, not generative limb physics |
| Voice Acting (TTS) | `espeak-ng` (`espeakng-loader`) | GPL-3.0 | Offline CPU formant speech in 100+ languages incl. EN & ID | Synthetic/robotic tone compared to neural TTS |
| Voice Acting Upgrade (Optional CPU) | `kokoro-onnx` (`kokoro-v1.0.int8.onnx`) | Apache-2.0 + MIT | Near real-time neural voices on CPU (~115 MB weights) | Requires downloading 115 MB weights from GitHub Releases; no Indonesian voice yet |
| SFX & Background Music | `procedural-dsp-audio-v1` (NumPy + WAV) | MIT / CC0 output | Procedural ambience (rain/wind/drone), foley & harmonic score | Synthetic DSP textures rather than acoustic studio instruments |
| Subtitles & Video Render | Script-Timed SRT + FFmpeg | MIT + FFmpeg | Audio-duration aligned SRT/VTT + multi-track MP4 muxing | None — produces broadcast-valid H.264/AAC MP4 |

---

## 2. Path B — Local Consumer GPU Stack ($0 Self-Hosted Neural Quality)

**Hardware required:** 8–24 GB NVIDIA VRAM (or Apple Silicon 16–32 GB unified memory), 16–32 GB RAM, 60–150 GB SSD.

| Stage | Recommended Free Model / Tool | VRAM Needed | License |
| --- | --- | --- | --- |
| Story & Script | **Ollama** (`qwen3:8b` or `llama3.2:3b` Q4) | 4–6 GB | MIT (Ollama) / Apache-2.0 (`qwen3`) |
| Character & Scene Art | **ComfyUI** + **FLUX.2 [klein] 4B** or **SDXL 1.0** | 8–13 GB | GPL-3.0 (ComfyUI) / Apache-2.0 (`FLUX.2 klein`) |
| Generative Video Clips | **ComfyUI** + **Wan 2.1 1.3B** or **CogVideoX-1.5 INT8** or **HunyuanVideo 1.5** | 8–14 GB | Apache-2.0 (Wan/CogVideoX) / Tencent Community (Hunyuan) |
| Neural Voice & Cloning | **Kokoro-82M** (CPU/GPU) or **Qwen3-TTS 0.6B** (3s clone) | 0–4 GB | Apache-2.0 |
| 2D / Face Lip Sync | **Rhubarb Lip Sync** (CPU 2D) or **MuseTalk 1.5** (GPU) | 0 / 6–8 GB | MIT |
| Rendering | **FFmpeg** + optional **Blender** headless | CPU / GPU | LGPL/GPL |

---

## 3. Path C — Hybrid Low-Hardware + Official Free Cloud APIs ($0, No Credit Card)

Ideal if your local PC has **no GPU** (4–8 GB RAM laptop) but has internet access and free developer accounts:

| Provider | Free Quota (Verified 2026-11-29) | Card Needed? | Best Role in Studio |
| --- | --- | --- | --- |
| **Google Gemini API** | Free tier on `gemini-2.5-flash` / `3.x Flash` (~5–15 RPM) | No | Story Writer, Script Breakdown, Character Bible, QC |
| **Groq API** | 30 RPM, 1,000 RPD, ~200K tokens/day (`gpt-oss-120b`, `qwen`) | No | Ultra-fast scene/shot JSON generation |
| **OpenRouter (`:free`)** | 20 RPM, 50 req/day (`:free` models) | No | Backup LLM routing |
| **Cloudflare Workers AI** | 10,000 Neurons/day (~170 FLUX.1 Schnell 4-step images/day if unshared) | No | Keyframe & Storyboard image generation |
| **Freesound API** | ~2,000 req/day (CC-licensed audio, attribution tracked) | No | Real foley & ambient SFX clips |
| **AI Horde** (Tier 3) | Unlimited anonymous/kudos queue (community GPUs) | No | Optional batch SD/SDXL art when speed isn't critical |

---

## 4. Services Explicitly Avoided or Flagged (Not Truly Free / Deprecated in 2026)

- **Hugging Face Inference Providers (Image):** No free monthly image credits for free accounts as of Oct–Nov 2026.
- **GitHub Models:** Retired July 30, 2026.
- **Cerebras Free Tier:** Converted to a 30-day $5 trial requiring a credit card.
- **Wav2Lip / F5-TTS / MusicGen / XTTS-v2 weights:** Open-source code, but pre-trained weights prohibit commercial use (`CC-BY-NC` / `CPML` / `LRS2`).
- **Chatterbox TTS & original `coqui-ai/TTS`:** Unmaintained / retired.
