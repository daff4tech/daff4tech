# System Architecture — AI Animation Studio

**Last Updated:** `2026-11-29`

---

## 1. Architectural Overview

AI Animation Studio is built as a local-first, hardware-aware multi-agent multimedia workspace combining a **Python FastAPI orchestration backend**, an **SQLite persistence layer**, a **real-time WebSocket + SSE progress bus**, a **pluggable AI Provider Registry**, an **FFmpeg video composition engine**, and a **React + TypeScript + Zustand studio IDE frontend**.

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  STUDIO WORKSPACE (frontend/ · React + TypeScript + Vite + Tailwind)    │
│  ├─ Dashboard & Project Wizard   ├─ Pipeline DAG & Live Agent Logs      │
│  ├─ Story & Script Breakdown     ├─ Character Bible (Lock/Approve)      │
│  ├─ Storyboard & Visual Studio   ├─ Voice Actor & Sound Design          │
│  ├─ Multi-Track Scene Timeline   ├─ Asset Library & Provenance Viewer   │
│  ├─ Quality Control & FFmpeg     └─ Hardware & Provider Registry        │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ Relative HTTP (/api, /media) + WS (/ws)
┌───────────────────────────────▼─────────────────────────────────────────┐
│  FASTAPI ORCHESTRATION BACKEND (backend/app/)                           │
│  ├─ API Routers (projects, agents, workflow, assets, providers, render) │
│  ├─ Async Dependency-Graph Workflow Engine (background job queue)       │
│  ├─ 11 Specialized Production Agents (shared structured project state)  │
│  ├─ Capability-Based Provider Router (Tier 1 -> Tier 2 -> Tier 3)       │
│  ├─ Security Layer (Env secrets, path jail, upload validation)          │
│  └─ SQLite Storage (backend/data/studio.db) + Local Media Vault         │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ Subprocess / Local HTTP / Optional Cloud
┌───────────────────────────────▼─────────────────────────────────────────┐
│  MEDIA & INFERENCE EXECUTION ENGINES                                    │
│  ├─ Tier 1 Local: Ollama, llama.cpp, ComfyUI, Kokoro-ONNX, Piper,       │
│  │                eSpeak NG, Blender CLI, FFmpeg v9.0.2, Pillow, DSP    │
│  ├─ Tier 2 Free APIs: Gemini Flash, Groq, OpenRouter, Cloudflare,       │
│  │                    Freesound (all optional, user-keyed)              │
│  └─ Tier 3 Community: AI Horde, edge-tts (disabled/flagged honestly)    │
└─────────────────────────────────────────────────────────────────────────┘
```

> **Note on Legacy Repository Files:** Existing D4Tech Hub v4.2.1 files (`server.js`, `src/`, `public/`, `docs/index.html`) are preserved untouched in the repository; see `docs/D4TECH_HUB_README.md`.

---

## 2. Multi-Agent Production Pipeline (11 Agents)

Agents never operate as disconnected chatbots. Every agent reads from and writes to normalized SQLite tables (`stories`, `characters`, `scenes`, `shots`, `assets`, `audio_tracks`, `video_tracks`, `subtitle_tracks`) and logs execution telemetry in `agent_runs`.

### Stage Dependency Graph (DAG)

```text
1. Creative Director (creative_director)
   └─▶ 2. Story Writer (story_writer)
          └─▶ 3. Script & Scene Breakdown (script_breakdown)
                 ├─▶ 4. Character Designer (character_designer) ──┐
                 └─▶ 5. Storyboard Artist (storyboard_artist) ────┼─▶ 6. Visual Generator (visual_generator)
                                                                  │      └─▶ 7. Animation Agent (animation_agent) ──┐
                 ┌────────────────────────────────────────────────┘                                                 │
                 ├─▶ 8. Voice Actor (voice_actor) ──────────────────────────────────────────────────────────────────┼─▶ 10. Editor (editor)
                 └─▶ 9. Sound Designer (sound_designer) ────────────────────────────────────────────────────────────┘      └─▶ 11. Quality Control (quality_control)
```

### Parallelism & Concurrency
- Independent stages (e.g., `character_designer` and `storyboard_artist`, or `voice_actor` and `sound_designer`, or generating separate scene visuals/clips) can run concurrently up to the hardware concurrency limit:
  - **Mode A (Local Low Resource):** `max_concurrency = 1` (sequential safety on 2–4 GB RAM CPUs)
  - **Mode B (Local GPU):** `max_concurrency = 2` (or configurable)
  - **Mode C (Hybrid):** `max_concurrency = 3` (offloads text/image to free APIs while CPU handles audio/FFmpeg)
- Stages track strict statuses: `Pending`, `Ready`, `Running`, `Waiting`, `Completed`, `Failed`, `Skipped`, `Requires Approval`.
- Retrying from Stage `N` marks downstream dependent stages ready to re-run while respecting **locked/approved character references** (never silently overwriting `characters.locked == true`).

---

## 3. Provider Adapter & Capability Routing Architecture

Every provider implements a category interface under `backend/app/providers/`:
- `TextProvider`
- `ImageProvider`
- `VideoProvider`
- `SpeechProvider`
- `AudioProvider`
- `SubtitleProvider`

### Capability-Based Selection Flow
When an agent requests a capability (e.g. `ImageProvider.generate_image`):
1. Check project/stage explicit provider override if set by user.
2. Otherwise evaluate configured providers according to the active Hardware Mode (`Mode A`, `Mode B`, `Mode C`).
3. Verify `enabled`, `is_available()`, model availability, and resource constraints (e.g., reject local 14B video diffusion in Mode A with no GPU).
4. Execute and attach **real provenance metadata** (`source_provider`, `source_model`, `prompt`, `license_name`, `duration_ms`) to the created `Asset` and `GenerationHistory`.
5. Never fabricate success: if an external provider fails (timeout, 429 rate limit, missing key, offline host), the failure is logged transparently, and the user or fallback policy decides whether to use the local fallback engine (clearly labeled as fallback).

---

## 4. Rendering & Media Pipeline

1. **Layered Asset Generation:** The local illustrative renderer or ComfyUI generates scene visuals (`16:9`, `9:16`, or `1:1`). For Mode A layered animation, `visual_generator` outputs both composited scene frames and separate `background` + transparent RGBA `character_fg` PNGs.
2. **Animation / Motion Generation (`animation_agent`):**
   - If a generative video backend (ComfyUI Wan2.1/LTX-Video or Blender CLI) is connected and enabled, it renders native video clips.
   - Otherwise, `ffmpeg_motion` generates genuine H.264 `.mp4` clips using `zoompan` (Ken Burns In/Out, Pan L→R / R→L, Tilt) or **2.5D multi-layer parallax compositing** (panning background behind separately drifting foreground character layer), explicitly tagged `motion_fallback`.
3. **Voice & Audio (`voice_actor` + `sound_designer`):**
   - Narration and per-character dialogue lines are synthesized individually, measured for exact duration, and placed sequentially inside each scene's audio timeline.
   - Procedural DSP or Freesound CC-tracked SFX + mood-matched music beds are mixed per scene.
4. **Synchronized Final Render (`editor` + FFmpeg Engine):**
   - Scene video clips are adjusted/looped/trimmed to cover the exact audio duration if narration exceeds visual duration (configurable sync mode).
   - Transitions (`fade` / `xfade` crossfade) join scenes smoothly.
   - Multi-track audio is normalized and mixed with background music ducking (`-16 dB` bed under active dialogue/narration).
   - SRT & WebVTT subtitles are generated from exact measured speech clip offsets and optionally burned in via FFmpeg `subtitles` filter.
   - Output targets: `480p`, `720p`, `1080p` at `16:9`, `9:16`, or `1:1` (`24` or `30 fps`), streamed with live progress via WebSocket/SSE.

---

## 5. Persistence & Security

- **Database:** SQLite (`backend/data/studio.db`) with WAL mode enabled for safe concurrent reads/writes.
- **Asset Storage:** Project-scoped directories under `backend/data/projects/{project_id}/assets/`.
- **API Keys & Secrets:** Loaded from environment variables or stored server-side in `backend/data/.secrets.json` (gitignored, file permissions `0600`). API responses **only return boolean `has_api_key` and masked tail (`••••1234`)** — secrets are never sent to the browser.
- **Path Traversal Protection:** Every file download/preview endpoint resolves canonical paths (`Path.resolve()`) and verifies containment within the allowed project storage root.
- **Input & Upload Validation:** Strict MIME/extension allowlists and file size limits (`25 MB` max upload) with subprocess timeouts on every FFmpeg/CLI call.
