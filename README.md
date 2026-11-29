# AI Animation Studio — Zero-Cost Multi-Agent Story-to-Animation Workspace

> **Operating Cost Target:** **$0.00** (Zero-cost-first architecture prioritizing local open-source execution, hardware-adaptive fallbacks, and verified free tiers).
>
> *Original repository notice:* The pre-existing **D4Tech Hub v4.2.1** documentation is preserved intact at [`docs/D4TECH_HUB_README.md`](docs/D4TECH_HUB_README.md), and all existing Node.js/PWA/GitHub Pages files remain untouched.

---

## Overview

**AI Animation Studio** is a full-stack, multi-agent story-to-animation production workspace inspired by Blender, DaVinci Resolve, and modern AI IDEs. Enter a single story idea and watch **11 specialized AI/media agents** collaborate through a transparent, editable, retryable DAG pipeline to produce a complete rendered MP4 short film with synchronized voiceover, SFX, music, and SRT subtitles:

```
User Idea
  └─▶ 1. Creative Director        (visual style, palette, pacing, audio direction)
  └─▶ 2. Story Writer             (logline, synopsis, 3-act beats, narration)
  └─▶ 3. Script & Scene Breakdown (scene table, dialogue, emotional tone, timing)
  └─▶ 4. Character Designer       (character bible, palettes, locked reference sheets)
  └─▶ 5. Storyboard Artist        (shot camera planning + storyboard frames)
  └─▶ 6. Visual Generation Agent  (composite key visuals + separate BG/FG parallax layers)
  └─▶ 7. Animation Agent          (ComfyUI video / Blender / FFmpeg 2.5D parallax & Ken Burns)
  └─▶ 8. Voice Actor              (per-character voice synthesis + measured durations)
  └─▶ 9. Sound Designer           (SFX, ambience & score + per-asset license tracking)
  └─▶ 10. Editor                  (multi-track timeline sync + SRT subtitles + FFmpeg MP4 render)
  └─▶ 11. Quality Control Agent   (end-to-end validation, sync audit, QC score)
```

---

## Key Features

- **100% Functional $0 CPU Offline Fallback (Mode A)**: Works immediately without a GPU or paid API keys using built-in narrative planning, layered Pillow illustration rendering, FFmpeg 2.5D BG/FG parallax + Ken Burns motion (`is_generative_ai=False` transparently flagged), offline `libespeak-ng` speech synthesis, procedural `CC0` WAV SFX/music synthesis, and H.264/AAC MP4 rendering.
- **Hardware-Adaptive Execution Modes**:
  - **Mode A (`local_low_resource`)**: Sequential CPU execution, 480p/720p, built-in zero-dependency engines.
  - **Mode B (`local_gpu`)**: Ollama / llama.cpp + ComfyUI (FLUX.1 schnell / SDXL / Wan 2.1) + Kokoro-82M ONNX / Qwen3-TTS.
  - **Mode C (`hybrid`)**: Verified free-tier cloud APIs (Google Gemini, Groq, OpenRouter `:free`, Cloudflare Workers AI, AI Horde, Freesound) combined with local FFmpeg editing.
- **Interactive Studio IDE UI (Dark Mode)**:
  - Project Creation Wizard & JSON Bundle Export/Import
  - Live 11-Stage DAG Graph with **Pause / Resume / Cancel / Retry / Retry From Stage / Skip / Inline JSON Output Edit / Approval Gates**
  - Editable Story Bible & Scene Script Breakdown (Add, Delete, Reorder scenes)
  - Character Bible with **Approved/Locked protection** + live **Test Voice** audition
  - Storyboard & Shot Inspector with per-shot **Storyboard / Visual / 2.5D Motion** regeneration
  - DaVinci-style **Multi-Track Timeline** (Video, Narration, Dialogue, SFX/Ambience, Music, Subtitles) + HTML5 Program Monitor
  - Asset Library with **Provider, Model & License provenance** + Media Upload + On-Demand Audio Synth
  - Final Render Console (`16:9`, `9:16`, `1:1`; `480p`, `720p`, `1080p`; burn-in subtitles; audio mix sliders) + QC Audit Report
- **Security & Robustness**:
  - API secrets stored server-side in `.secrets.json` and masked (`••••XXXX`) before reaching the browser
  - Strict filename sanitization & path-traversal jails on `/media/...` and uploads
  - Input validation via Pydantic v2 & SQLite WAL persistence

---

## Quick Start — 4 Cara Termudah Menggunakan ($0)

1. **Windows (1-Klik Double-Click)**:
   Jalankan [`scripts/start_studio.bat`](scripts/start_studio.bat) — otomatis membuat `.venv`, install dependensi, build UI, membuka browser, dan menjalankan studio di `http://127.0.0.1:8000`.
2. **Linux / macOS (1 Perintah Terminal)**:
   ```bash
   chmod +x scripts/start_studio.sh && ./scripts/start_studio.sh
   ```
3. **Google Colab Gratis (NVIDIA T4 GPU + URL HTTPS Publik Instan)**:
   Buka [`deploy/AI_Animation_Studio_Colab.ipynb`](deploy/AI_Animation_Studio_Colab.ipynb) di Google Colab, klik **Runtime → Run all**, lalu klik link `https://...trycloudflare.com` yang muncul.
4. **Docker / Hugging Face Spaces (Gratis 16 GB RAM, 2 vCPU)**:
   ```bash
   docker compose -f docker-compose.studio.yml up --build
   ```
   Atau lihat [`deploy/HUGGINGFACE_SPACES.md`](deploy/HUGGINGFACE_SPACES.md) dan [`render.studio.yaml`](render.studio.yaml).
   *(Jika Anda men-deploy `frontend/` secara terpisah ke Vercel memakai [`frontend/vercel.json`](frontend/vercel.json), klik tombol **Connect Server** di pojok kanan atas UI dan masukkan URL backend Docker / HF Spaces / Colab Anda!)*

Menjalankan automated tests:
```bash
.venv/bin/pytest -v backend/tests/
```

---

## Documentation Index

- [`docs/AI_PROVIDER_RESEARCH.md`](docs/AI_PROVIDER_RESEARCH.md) — Current 2026-11-29 evaluation of free/local AI & media models, licenses, hardware needs, and non-free caveats
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Multi-agent orchestration DAG, capability routing, SQLite schema, and rendering architecture
- [`docs/FREE_STACK.md`](docs/FREE_STACK.md) — Verified $0 stacks across CPU Offline (Mode A), Local GPU (Mode B), and Hybrid Free APIs (Mode C)
- [`docs/INSTALLATION.md`](docs/INSTALLATION.md) — Setup, optional Kokoro/Ollama/ComfyUI/API configuration, and dev commands
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — Verified implementation matrix and Phase 2–4 milestones
- [`docs/D4TECH_HUB_README.md`](docs/D4TECH_HUB_README.md) — Original D4Tech Hub documentation preserved
