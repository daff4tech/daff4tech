# AI Animation Studio — Status & Roadmap

## Component Status Legend
- **Implemented & Tested**: Code runs end-to-end and passes automated tests in `backend/tests/`.
- **Implemented (Requires External Runtime/Key)**: Code and adapter implemented; needs external local daemon (e.g., Ollama/ComfyUI/Blender) or user's free API key to verify live remote inference.
- **Planned**: Future enhancement not yet implemented.

## Current Implementation Matrix (Verified 2026-11-29)

| Module / Capability | Status | Notes |
|---|---|---|
| FastAPI + SQLite WAL 15-table persistence | **Implemented & Tested** | Projects, stories, characters, scenes, shots, assets, workflows, agent_runs, tracks, renders, approvals |
| 11-Agent DAG Orchestrator + Pause/Resume/Cancel/Retry-From | **Implemented & Tested** | Real dependency checks, approval gates, stage logs, inline JSON output editing |
| Offline CPU Narrative Engine (`local_narrative_engine`) | **Implemented & Tested** | Zero-dependency story, 3-act beat planner, character designer, scene & camera planner |
| Offline 2D Layered Illustrator (`local_canvas_illustrator`) | **Implemented & Tested** | Character reference sheets, storyboards, and composite + BG/FG PNG layers |
| FFmpeg 2.5D Parallax & Ken Burns Motion Engine (`ffmpeg_motion`) | **Implemented & Tested** | Real H.264 MP4 synthesis; explicitly tagged `is_generative_ai=False` |
| Offline Speech Synthesis (`espeak_ng` via `espeakng-loader`) | **Implemented & Tested** | Real PCM WAV generation per character voice profile |
| Procedural CC0 Audio Synth (`local_audio_synth`) | **Implemented & Tested** | NumPy WAV synthesis for SFX, ambience, and harmonic score (`CC0-1.0`) |
| Multi-Track FFmpeg MP4 Render + SRT/VTT Subtitles | **Implemented & Tested** | Crossfades, `amix` audio tracks, aspect ratios `16:9`/`9:16`/`1:1`, `480p`/`720p`/`1080p` |
| Security (Masked `.secrets.json`, Path Traversal Jail, Upload Check) | **Implemented & Tested** | Verified in `test_providers_and_security.py` |
| React 19 + Vite + Tailwind Dark Studio IDE | **Implemented & Tested** | Built cleanly (`dist/`), served by FastAPI, interactive timeline/workflow/render views |
| Ollama / llama.cpp / Gemini / Groq / OpenRouter / Cloudflare LLM | **Implemented (External)** | Full HTTP adapters + `Test Connection` implemented |
| ComfyUI Image & Wan/AnimateDiff Video / AI Horde / Cloudflare Image | **Implemented (External)** | Full HTTP adapters + workflow payloads implemented |
| Kokoro-82M ONNX / Piper TTS / Edge TTS | **Implemented (External)** | Kokoro needs ~115 MB ONNX download (blocked inside restricted sandbox, ready on standard host) |
| Freesound API / `faster-whisper` STT | **Implemented (External)** | Adapters ready; activates when key or package is configured |
| Rhubarb Lip Sync 2D Mouth Shapes + LivePortrait / MuseTalk | **Planned** | Documented in `docs/AI_PROVIDER_RESEARCH.md` for Phase 2 facial animation |
| Multi-user Auth / Cloud Object Storage | **Planned** | Single-user local workstation scope in v1.0 |

## Next Roadmap Milestones
1. **Phase 2 — 2D Lip-Sync & Expression Layers**: Integrate `rhubarb-lip-sync` (`MIT`) mouth-shape phoneme timelines onto character foreground PNG layers for talking scenes on CPU.
2. **Phase 3 — ComfyUI Visual Workflow Templates**: Exportable/importable ComfyUI JSON node graphs for IP-Adapter / ControlNet character consistency.
3. **Phase 4 — Beat-Synced Waveform Timeline**: Render real audio amplitude waveform peaks on the NLE timeline lanes (`wavesurfer` / backend peak array).
