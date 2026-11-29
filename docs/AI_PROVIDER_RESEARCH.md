# AI Provider & Open-Source Tooling Research Report

**Project:** AI Animation Studio — Multi-Agent Story-to-Animation Workspace  
**Research Verification Date:** `2026-11-29`  
**Operating Cost Target:** `$0` (Zero mandatory paid APIs, subscriptions, or billing-activated cloud tiers)

---

## Executive Summary & Critical 2026 Reality Check

Extensive verification conducted on `2026-11-29` revealed major shifts across popular "free" AI services compared to 2024–2025 tutorials:

1. **Hugging Face Inference Providers:** Free accounts receive **$0 monthly image generation credits** (and only `$0.10/month` or `$0` credit depending on account status as of Oct–Nov 2026); free GPU image generation via HF Inference API is **no longer viable without purchasing credits or PRO ($9/mo)**. However, Hugging Face **Spaces ZeroGPU** still grants verified accounts >30 days old up to 2 Gradio ZeroGPU Spaces (`5 min/day` quota).
2. **GitHub Models:** Retired on **July 30, 2026** (migrated to Azure AI Foundry / Copilot).
3. **Cerebras Inference:** Shifted from permanent free tier to a **$5 30-day trial requiring a credit card**.
4. **Pollinations.ai:** Shifted primary API (`gen.pollinations.ai`) toward a **Pollen credit system** (`1.5 Pollen/week` free tier on Spore / ~1 req/15s anonymous; legacy `image.pollinations.ai` endpoints may watermark or throttle).
5. **Coqui TTS:** Original `coqui-ai/TTS` has been unmaintained since Feb 2024 and `coqui.ai` is offline. The active successor is **Idiap Research Institute's fork (`idiap/coqui-ai-TTS` / `coqui-tts`)** under MPL-2.0, though **XTTS-v2 weights remain non-commercial** (CPML).
6. **Piper TTS:** Original `rhasspy/piper` (MIT) was archived; active development moved to **`OHF-Voice/piper1-gpl` (`piper-tts` >=1.8.0)** under **GPL-3.0-or-later**.
7. **Chatterbox TTS:** Retired in **August 2026** (MIT, unmaintained research).
8. **License vs. Weights Distinction:** Several open-source codebases (MIT/Apache-2.0) ship **non-commercial weights**: `F5-TTS` (`CC-BY-NC-4.0`), `MusicGen / AudioCraft` (`CC-BY-NC-4.0`), `Wav2Lip` (`non-commercial LRS2`), `FLUX.1 [dev]` (non-commercial). Permissive commercial-safe alternatives verified in 2026 include **FLUX.1 [schnell] / FLUX.2 [klein]** (`Apache-2.0`), **Wan 2.1/2.2** (`Apache-2.0`), **Kokoro-82M** (`Apache-2.0`), **Qwen3-TTS** (`Apache-2.0`), **MuseTalk** (`MIT`), **LatentSync** (`Apache-2.0` / `OpenRAIL++`), and **Rhubarb Lip Sync** (`MIT`).

Accordingly, AI Animation Studio adopts a strict **4-Tier Priority Architecture**:
- **Tier 1:** 100% free, local open-source software & offline deterministic/procedural engines (guaranteed to work out of the box at $0 with zero external dependencies).
- **Tier 2:** Official, currently active free API tiers requiring no credit card (optional; disabled until user provides their own key).
- **Tier 3:** Free community/unofficial services with transparent queue, rate-limit, or stability caveats (disabled by default; explicit warnings shown).
- **Tier 4:** Optional external integrations disabled by default and never required for core workflows.

---

## Coverage Matrix by Production Stage (A–Q)

| Code | Production Stage | Tier 1 (Local / Built-in $0) | Tier 2 (Official Free API) | Tier 3 (Community / Caveats) |
| --- | --- | --- | --- | --- |
| **A** | Story writing & reasoning | Ollama, llama.cpp, Local Narrative Engine | Google Gemini Flash, Groq, OpenRouter `:free`, Cloudflare Workers AI | AI Horde Text (KoboldAI workers) |
| **B** | Script formatting | Ollama/llama.cpp (JSON mode), Local Narrative Engine | Gemini Flash, Groq (`gpt-oss-120b`), OpenRouter `:free` | — |
| **C** | Storyboard creation | Local Canvas Storyboard Illustrator, ComfyUI | Cloudflare Workers AI (`flux-1-schnell`) | AI Horde |
| **D** | Character reference generation | Local Character Bible Sheet Renderer, ComfyUI (+ IP-Adapter) | Cloudflare Workers AI | AI Horde |
| **E** | Text-to-image | ComfyUI (FLUX.2 klein / FLUX.1 schnell / SDXL / SD 1.5), Local Canvas Illustrator | Cloudflare Workers AI (`flux-1-schnell`) | AI Horde (`stablehorde.net`), Pollinations (legacy/caveats) |
| **F** | Image-to-image | ComfyUI (`img2img` / ControlNet / IP-Adapter), Pillow compositor | — | AI Horde (`img2img` workers) |
| **G** | Image-to-video | ComfyUI (Wan 2.2 I2V / LTX-Video / HunyuanVideo 1.5), Blender CLI | — | — |
| **H** | Text-to-video | ComfyUI (Wan 2.1 1.3B / CogVideoX-1.5 / LTX-2.3), Blender CLI | — | — |
| **I** | Motion generation (Fallback & 2.5D) | **FFmpeg Motion Engine** (`zoompan`, pan, zoom, 2.5D parallax overlay), Blender CLI | — | — |
| **J** | Text-to-speech | **Kokoro-82M (`kokoro-onnx`)**, **Piper (`piper1-gpl`)**, **eSpeak NG (`espeakng-loader`)** | — | `edge-tts` (unofficial MS Edge online service) |
| **K** | Voice cloning (consent required) | **Qwen3-TTS** (Apache-2.0), Coqui `coqui-tts` XTTS-v2 (non-commercial weights) | — | — |
| **L** | Sound effects | **Local Procedural Audio Synth** (`numpy` + FFmpeg DSP), Stable Audio Open | **Freesound API** (CC-licensed + attribution tracking) | — |
| **M** | Background music | **Local Procedural Score Synth** (chords/arps/pads), MusicGen (CC-BY-NC) | Freesound API (CC music loops) | — |
| **N** | Lip synchronization | **Rhubarb Lip Sync** (CPU 2D phoneme sync), **MuseTalk** (GPU), **LatentSync** (GPU), LivePortrait | — | — |
| **O** | Video rendering | **FFmpeg** (v9.0.2 / system), **MoviePy 2.x**, Blender headless Cycles/EEVEE | — | — |
| **P** | Subtitle generation | **Script-Timed SRT/VTT Engine** (audio-duration aligned), **faster-whisper**, **whisper.cpp** | Groq Whisper (rate-limited free tier) | — |
| **Q** | Media editing | **FFmpeg** filtergraphs + Built-in Multi-Track Studio Timeline, MoviePy | — | — |

---

## Detailed Technology Evaluation

### A & B. Story Writing, Reasoning & Script Formatting

#### 1. Ollama
- **Technology name:** Ollama
- **Official URL:** https://ollama.com
- **GitHub URL:** https://github.com/ollama/ollama
- **Model name:** `qwen3:8b`, `llama3.2:3b`, `gemma3:4b`, `mistral:7b` (GGUF Q4_K_M)
- **Capability:** A (Story writing/reasoning), B (Structured JSON script generation)
- **Integration method:** Local REST API (`http://127.0.0.1:11434/api/chat` and OpenAI-compatible `/v1/chat/completions`)
- **Hardware requirement:** 1–3B models run on CPU with 8 GB RAM; 7–8B Q4 models require ~6–8 GB VRAM or 16 GB system RAM (CPU speed ~5–15 tok/s, GPU ~40–95 tok/s).
- **Free status:** 100% Free, local self-hosted.
- **Limitations:** Requires user local installation & pulling multi-GB weights; slow on low-core CPU without GPU.
- **License:** MIT License (engine); model weights carry their respective licenses (Apache-2.0 for Qwen/Mistral, Llama Community License for Llama).
- **Integration priority:** Tier 1 (Primary Local LLM)
- **Research verification date:** `2026-11-29`

#### 2. llama.cpp (`llama-server`)
- **Technology name:** llama.cpp
- **Official URL:** https://github.com/ggml-org/llama.cpp
- **GitHub URL:** https://github.com/ggml-org/llama.cpp
- **Model name:** Any GGUF model (`Qwen`, `Phi-3/4`, `Llama`, `Gemma`, `Mistral`)
- **Capability:** A, B
- **Integration method:** Local OpenAI-compatible HTTP server (`http://127.0.0.1:8080/v1/chat/completions`)
- **Hardware requirement:** Pure C/C++ with zero Python dependencies; supports AVX/AVX2/NEON CPU, CUDA, Metal, Vulkan, HIP. ~0.5 GB RAM per 1B parameters at Q4.
- **Free status:** 100% Free, local self-hosted.
- **Limitations:** User must compile/download binary and GGUF files manually.
- **License:** MIT License
- **Integration priority:** Tier 1 (Low-overhead Local LLM)
- **Research verification date:** `2026-11-29`

#### 3. Google Gemini API (AI Studio Free Tier)
- **Technology name:** Google Gemini API
- **Official URL:** https://ai.google.dev
- **GitHub URL:** https://github.com/google-gemini
- **Model name:** `gemini-2.5-flash`, `gemini-2.5-flash-lite`, `gemini-3.5-flash` / `3.x Flash`
- **Capability:** A, B (Long-context reasoning, structured JSON output)
- **Integration method:** REST API (`generativelanguage.googleapis.com/v1beta/models/...:generateContent`) with `GEMINI_API_KEY`
- **Hardware requirement:** Cloud API (0 local GPU/RAM)
- **Free status:** Free tier available without credit card on Flash & Flash-Lite models (Pro & image-output models are not free).
- **Limitations:** Rate limited (~5–15 RPM, daily RPD caps reset midnight Pacific); Google's free tier terms permit using prompts/outputs to improve Google products outside EU/UK/EEA. Requires internet & Google AI Studio key.
- **License:** Proprietary API service
- **Integration priority:** Tier 2 (Optional Official Free Cloud API)
- **Research verification date:** `2026-11-29`

#### 4. Groq API (Free Plan)
- **Technology name:** GroqCloud API
- **Official URL:** https://console.groq.com
- **GitHub URL:** https://github.com/groq
- **Model name:** `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen3` variants (note: Llama models were removed from Groq's free plan in late 2026)
- **Capability:** A, B (High-speed structured story/script generation), P (Whisper API transcription)
- **Integration method:** OpenAI-compatible REST (`https://api.groq.com/openai/v1/chat/completions`) with `GROQ_API_KEY`
- **Hardware requirement:** Cloud API
- **Free status:** Permanent free developer plan, no credit card required.
- **Limitations:** ~30 RPM, 1,000 RPD, ~8K TPM / 200K TPD token ceiling on large models (`gpt-oss-120b`). Daily token cap is the main constraint.
- **License:** Proprietary inference platform serving open-weight models
- **Integration priority:** Tier 2 (Optional Official Free Cloud API)
- **Research verification date:** `2026-11-29`

#### 5. OpenRouter (`:free` Tier)
- **Technology name:** OpenRouter
- **Official URL:** https://openrouter.ai
- **GitHub URL:** https://github.com/OpenRouterTeam
- **Model name:** `openrouter/free` and `:free`-suffixed models (~14–19 rotating open-weight models)
- **Capability:** A, B
- **Integration method:** OpenAI-compatible REST (`https://openrouter.ai/api/v1/chat/completions`) with `OPENROUTER_API_KEY`
- **Hardware requirement:** Cloud API
- **Free status:** Free tier without credit card (`20 RPM`, `50 requests/day`; `1,000/day` only if account previously topped up `$10`).
- **Limitations:** Free model roster rotates frequently; upstream congestion causes frequent 429 rate-limit errors.
- **License:** Proprietary router over underlying open/proprietary models
- **Integration priority:** Tier 2 (Optional Backup Free Cloud API)
- **Research verification date:** `2026-11-29`

#### 6. Cloudflare Workers AI
- **Technology name:** Cloudflare Workers AI
- **Official URL:** https://developers.cloudflare.com/workers-ai/
- **GitHub URL:** https://github.com/cloudflare
- **Model name:** `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `@cf/black-forest-labs/flux-1-schnell`
- **Capability:** A, B, E (Text-to-Image)
- **Integration method:** REST (`https://api.cloudflare.com/client/v4/accounts/{id}/ai/run/{model}`) with `CF_ACCOUNT_ID` + `CF_API_TOKEN`
- **Hardware requirement:** Cloud API
- **Free status:** 10,000 Neurons/day free on Workers Free plan (no credit card; resets 00:00 UTC). ~58 Neurons per 1024x1024 4-step FLUX.1 Schnell image (~170 images/day if unshared).
- **Limitations:** Shared Neuron pool across text + image calls; Workers Free hard-stops at 10k Neurons/day.
- **License:** Cloudflare terms + underlying model licenses (FLUX.1 Schnell Apache-2.0)
- **Integration priority:** Tier 2 (Optional Official Free Cloud API)
- **Research verification date:** `2026-11-29`

#### 7. Local Deterministic Narrative Engine (Built-In)
- **Technology name:** AI Animation Studio Beat & Cinematography Planner
- **Official URL:** Internal workspace module (`backend/app/providers/text_providers.py`)
- **GitHub URL:** Part of this repository
- **Model name:** `deterministic-beat-planner-v1`
- **Capability:** A, B (Always-available offline structured story, character bible, scene breakdown, shot planning, QC heuristics)
- **Integration method:** In-process Python execution
- **Hardware requirement:** CPU only, <10 MB RAM, 0 GPU
- **Free status:** 100% Free, offline, zero quota.
- **Limitations:** Rule/template-driven narrative synthesis; less creative nuance than an 8B–70B LLM. Honestly labeled as deterministic fallback whenever used.
- **License:** Project open-source license (MIT)
- **Integration priority:** Tier 1 (Guaranteed Zero-Cost Offline Fallback)
- **Research verification date:** `2026-11-29`

---

### C, D, E, F. Storyboard, Character Reference, Text-to-Image & Image-to-Image

#### 8. ComfyUI
- **Technology name:** ComfyUI
- **Official URL:** https://www.comfy.org
- **GitHub URL:** https://github.com/Comfy-Org/ComfyUI
- **Model name:** `FLUX.2 [klein] 4B` (Apache-2.0), `FLUX.1 [schnell]` (Apache-2.0), `SDXL 1.0` (OpenRAIL), `SD 1.5` (OpenRAIL), `SD 3.5 Medium/Large` (Stability Community)
- **Capability:** C, D, E, F, G, H (via node workflows + ControlNet + IP-Adapter for character consistency)
- **Integration method:** Local REST + WebSocket API (`http://127.0.0.1:8188/prompt`, `/history/{id}`, `/view`)
- **Hardware requirement:** 4–6 GB VRAM (SD 1.5), 8–12 GB VRAM (SDXL), 12–16 GB VRAM (FLUX.2 Klein 4B / FLUX.1 Schnell FP8/GGUF), 16–32 GB system RAM, 50–200 GB SSD. CPU-only is impractically slow.
- **Free status:** 100% Free to self-host (note: Comfy Cloud is a separate paid product and is NOT used).
- **Limitations:** Requires local NVIDIA/AMD/Apple Silicon GPU and manual model checkpoint downloads.
- **License:** GPL-3.0 (ComfyUI); model licenses vary (`FLUX.1 [dev]` is non-commercial; `FLUX.1 [schnell]` & `FLUX.2 [klein]` are Apache-2.0).
- **Integration priority:** Tier 1 (Primary Local GPU Visual & Video Engine)
- **Research verification date:** `2026-11-29`

#### 9. AUTOMATIC1111 / Stable Diffusion WebUI Forge
- **Technology name:** SD WebUI Forge / AUTOMATIC1111
- **Official URL:** https://github.com/lllyasviel/stable-diffusion-webui-forge
- **GitHub URL:** https://github.com/AUTOMATIC1111/stable-diffusion-webui & https://github.com/lllyasviel/stable-diffusion-webui-forge
- **Model name:** SD 1.5, SDXL, Flux NF4/FP8 (Forge)
- **Capability:** C, D, E, F
- **Integration method:** REST API (`/sdapi/v1/txt2img`, `/sdapi/v1/img2img`) when launched with `--api`
- **Hardware requirement:** 4–6 GB VRAM minimum (Forge NF4/SD1.5), 8–12 GB VRAM recommended.
- **Free status:** 100% Free self-hosted.
- **Limitations:** Original A1111 has been largely inactive since Feb 2025; ComfyUI offers superior memory management and native video support.
- **License:** AGPL-3.0 (A1111) / GPL-3.0 (Forge)
- **Integration priority:** Tier 4 (Compatible alternative to ComfyUI)
- **Research verification date:** `2026-11-29`

#### 10. AI Horde (Stable Horde)
- **Technology name:** AI Horde / Stable Horde
- **Official URL:** https://aihorde.net / https://stablehorde.net
- **GitHub URL:** https://github.com/Haidra-Org/AI-Horde
- **Model name:** Community-hosted Stable Diffusion, SDXL, Flux models
- **Capability:** C, D, E, F (also KoboldAI text)
- **Integration method:** Async REST API (`https://stablehorde.net/api/v2/generate/async` + polling `/status/{id}`), anonymous key `0000000000` or free registered key.
- **Hardware requirement:** 0 local GPU (volunteer distributed GPUs).
- **Free status:** 100% Free community-run service with kudos priority system.
- **Limitations:** Unpredictable queue times under heavy load; anonymous requests get lowest priority and may be throttled; prompts are processed by third-party volunteer GPU nodes (privacy caveat). Disabled by default until user enables Tier 3.
- **License:** AGPL-3.0 (server); output governed by selected model license.
- **Integration priority:** Tier 3 (Community Fallback — Disabled by Default)
- **Research verification date:** `2026-11-29`

#### 11. Pollinations.ai
- **Technology name:** Pollinations.ai
- **Official URL:** https://pollinations.ai
- **GitHub URL:** https://github.com/pollinations/pollinations
- **Model name:** SANA / Flux / community models
- **Capability:** E (Text-to-Image)
- **Integration method:** HTTP GET/REST
- **Hardware requirement:** Cloud API
- **Free status:** Mixed in late 2026: `gen.pollinations.ai` introduced Pollen credit billing (`1.5 Pollen/week` free Spore tier); legacy unauthenticated `image.pollinations.ai` is rate-limited (~1 req/15s) and may apply watermarks or fail under quota.
- **Limitations:** No SLA, shifting free allowance, potential watermarks on legacy endpoint.
- **License:** MIT (open-source repo); API terms apply.
- **Integration priority:** Tier 3 / Optional (Not relied upon for core functionality)
- **Research verification date:** `2026-11-29`

#### 12. Hugging Face Inference Providers & Spaces ZeroGPU
- **Technology name:** Hugging Face Hub / Inference Providers / Spaces
- **Official URL:** https://huggingface.co/docs/inference-providers/
- **GitHub URL:** https://github.com/huggingface/huggingface_hub
- **Model name:** Routed models & Gradio ZeroGPU Spaces (`gradio_client`)
- **Capability:** A, E, G, J (via Gradio Spaces)
- **Integration method:** Inference Router (`router.huggingface.co`) or `gradio_client`
- **Hardware requirement:** Cloud
- **Free status:** **NOT free for Inference Providers image generation** (Oct/Nov 2026: free accounts receive `$0` image credits and must buy credits or PRO). Spaces ZeroGPU offers `5 min/day` free GPU quota only for verified accounts >30 days old on hosted Gradio Spaces (cold starts 30–90s, 48h sleep).
- **Limitations:** Cannot be relied upon as a free automated backend for multi-scene animation rendering.
- **License:** Apache-2.0 (`huggingface_hub`), per-model weights.
- **Integration priority:** Tier 4 (Disabled by default; documented honestly as non-free for API credits)
- **Research verification date:** `2026-11-29`

#### 13. Local Layered Canvas & Character Sheet Renderer (Built-In)
- **Technology name:** AI Animation Studio Layered Pillow Illustrator
- **Official URL:** Internal workspace module (`backend/app/providers/image_providers.py`)
- **GitHub URL:** Part of this repository
- **Model name:** `layered-vector-illustrator-v1`
- **Capability:** C (Annotated Storyboard Panels), D (Character Reference Palette Sheets), E (Layered Background + Midground + Transparent Character Foreground PNGs)
- **Integration method:** In-process Python (`Pillow` 13.0)
- **Hardware requirement:** CPU only, <50 MB RAM, 0 GPU
- **Free status:** 100% Free, offline, instant (<0.2s/frame).
- **Limitations:** Stylized vector/geometric 2D illustration rather than photorealistic diffusion; designed specifically so Mode A users get clean, editable, multi-layer parallax assets without a GPU.
- **License:** MIT (Pillow HPND license)
- **Integration priority:** Tier 1 (Guaranteed Zero-Cost Offline Visual Engine)
- **Research verification date:** `2026-11-29`

---

### G, H, I. Image-to-Video, Text-to-Video & Motion Generation

#### 14. Wan 2.1 / Wan 2.2 (Alibaba Tongyi Lab)
- **Technology name:** Wan Video (`Wan2.1` / `Wan2.2`)
- **Official URL:** https://huggingface.co/Wan-AI
- **GitHub URL:** https://github.com/Wan-Video/Wan2.1 / https://github.com/Wan-Video/Wan2.2
- **Model name:** `Wan2.1-T2V-1.3B`, `Wan2.1-I2V-14B`, `Wan2.2-14B`
- **Capability:** G (Image-to-Video), H (Text-to-Video)
- **Integration method:** ComfyUI native video workflow nodes or Python `diffusers`
- **Hardware requirement:** `1.3B` runs on **8 GB VRAM** (480p); `14B` requires **12–24+ GB VRAM** (with GGUF/offloading) up to **65–80 GB VRAM** for unquantized 720p. 32–64 GB system RAM recommended.
- **Free status:** 100% Free self-hosted weights & code.
- **Limitations:** High VRAM & slow generation on consumer hardware; completely infeasible on CPU-only Mode A.
- **License:** **Apache-2.0** (commercial use permitted).
- **Integration priority:** Tier 1 (Local GPU Video — Mode B)
- **Research verification date:** `2026-11-29`

#### 15. LTX-Video / LTX-2.3 / LTX-2.5 (Lightricks)
- **Technology name:** LTX-Video / LTX-2
- **Official URL:** https://ltx.io
- **GitHub URL:** https://github.com/Lightricks/LTX-Video & https://github.com/Lightricks/LTX-2
- **Model name:** `LTX-Video 2B distilled`, `LTX-2.3 (22B FP8)`
- **Capability:** G (I2V), H (T2V, native audio in LTX-2.x)
- **Integration method:** ComfyUI workflow API / Diffusers
- **Hardware requirement:** 2B distilled: **6–12 GB VRAM**; LTX-2.3 FP8: **16–32 GB VRAM**.
- **Free status:** Free self-hosted weights.
- **Limitations:** LTX-2 models carry custom **LTX Community License** (verify commercial thresholds); high VRAM for LTX-2.x.
- **License:** Open-weight / LTX License (varies by version; 2B research/open)
- **Integration priority:** Tier 1 (Local GPU Video — Mode B)
- **Research verification date:** `2026-11-29`

#### 16. CogVideoX / CogVideoX-1.5 (THUDM / Zhipu)
- **Technology name:** CogVideoX
- **Official URL:** https://github.com/THUDM/CogVideo
- **GitHub URL:** https://github.com/THUDM/CogVideo
- **Model name:** `CogVideoX-2B`, `CogVideoX-1.5-5B`, `CogVideoX-5B-I2V`
- **Capability:** G, H
- **Integration method:** Hugging Face `diffusers` / ComfyUI
- **Hardware requirement:** **7–8 GB VRAM** (INT8 quantized 1.5-5B) to **18–24+ GB VRAM** (FP16).
- **Free status:** Free self-hosted.
- **Limitations:** Short clip lengths (~5s, 480p/720p), GPU mandatory.
- **License:** Apache-2.0 (2B & 1.5-5B; verify specific 5B checkpoints)
- **Integration priority:** Tier 1 (Local GPU Video — Mode B)
- **Research verification date:** `2026-11-29`

#### 17. HunyuanVideo 1.5 (Tencent)
- **Technology name:** HunyuanVideo 1.5
- **Official URL:** https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5
- **GitHub URL:** https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5
- **Model name:** `HunyuanVideo-1.5 (8.3B)`
- **Capability:** G, H (480p/720p + 1080p SR)
- **Integration method:** ComfyUI / Python CLI
- **Hardware requirement:** **14 GB VRAM minimum** (with offloading); 24 GB recommended.
- **Free status:** Free self-hosted weights.
- **Limitations:** **Tencent Hunyuan Community License excludes EU, UK, and South Korea** and requires separate license >100M MAU.
- **License:** Tencent Hunyuan Community License (geographically restricted)
- **Integration priority:** Tier 4 (Optional Local GPU — regional license caveat)
- **Research verification date:** `2026-11-29`

#### 18. AnimateDiff & Stable Video Diffusion (SVD)
- **Technology name:** AnimateDiff / Stable Video Diffusion
- **Official URL:** https://github.com/guoyww/AnimateDiff & https://github.com/Stability-AI/generative-models
- **GitHub URL:** `guoyww/AnimateDiff`, `Stability-AI/generative-models`
- **Model name:** `AnimateDiff v1.5.3` (SD 1.5 motion adapter), `SVD-XT`
- **Capability:** G (SVD), I (AnimateDiff motion over SD1.5/SDXL)
- **Integration method:** ComfyUI motion workflows
- **Hardware requirement:** **6–8 GB VRAM** (AnimateDiff SD1.5), **16 GB VRAM** (SVD).
- **Free status:** Free self-hosted.
- **Limitations:** Short 16-frame loops on AnimateDiff; SVD superseded by Wan 2.1/2.2 and LTX-Video.
- **License:** Apache-2.0 (AnimateDiff) / Stability AI Community License (SVD)
- **Integration priority:** Tier 4 (Legacy Local GPU option)
- **Research verification date:** `2026-11-29`

#### 19. Blender (Headless CLI 3D / 2.5D Animation)
- **Technology name:** Blender
- **Official URL:** https://www.blender.org
- **GitHub URL:** https://projects.blender.org/blender/blender
- **Model name:** Cycles / EEVEE Next engine (v4.5 LTS / v5.x)
- **Capability:** G, I, O (3D scenes, billboard camera flythrough, parallax planes)
- **Integration method:** Subprocess CLI (`blender --background --python render_scene.py`)
- **Hardware requirement:** CPU works for lightweight 2.5D/low-poly EEVEE/Cycles; GPU (CUDA/OptiX/HIP/Metal) strongly speeds up Cycles. Note: EEVEE in headless Linux may require virtual framebuffer (`xvfb`) unless using Blender 4.2+ Vulkan/EGL or Cycles CPU/GPU.
- **Free status:** 100% Free & Open Source.
- **Limitations:** Heavy binary (~300–500 MB) not pre-installed in minimal containers; adapter auto-detects `blender` executable.
- **License:** GPL-3.0
- **Integration priority:** Tier 1 (Optional Local 3D/2.5D Engine when installed)
- **Research verification date:** `2026-11-29`

#### 20. FFmpeg Motion & 2.5D Layer Parallax Engine (Built-In)
- **Technology name:** FFmpeg `zoompan` + Multi-Layer `overlay` Motion Generator
- **Official URL:** https://ffmpeg.org
- **GitHub URL:** https://github.com/FFmpeg/FFmpeg (bundled via PyPI `imageio-ffmpeg` v9.0.2)
- **Model name:** Deterministic Motion Filters (`ken_burns_in`, `ken_burns_out`, `pan_lr`, `pan_rl`, `tilt_up`, `parallax_25d`)
- **Capability:** I (Functional fallback animation from storyboard/layered PNGs), O, Q
- **Integration method:** Subprocess FFmpeg filtergraphs
- **Hardware requirement:** CPU only, <200 MB RAM, 0 GPU; runs everywhere!
- **Free status:** 100% Free, offline.
- **Limitations:** Animates camera motion & parallax layers rather than synthesizing new character limb deformation; clearly labeled `motion_fallback` and never disguised as generative AI video.
- **License:** LGPL-2.1+ / GPL-3.0 (Note: `imageio-ffmpeg` prebuilt static Linux binary includes `--enable-gpl --enable-libx264`).
- **Integration priority:** Tier 1 (Primary Guaranteed Motion Engine for Mode A)
- **Research verification date:** `2026-11-29`

---

### J & K. Text-to-Speech & Voice Cloning

#### 21. Kokoro-82M (`kokoro-onnx`)
- **Technology name:** Kokoro TTS (`kokoro-onnx`)
- **Official URL:** https://huggingface.co/hexgrad/Kokoro-82M
- **GitHub URL:** https://github.com/thewh1teagle/kokoro-onnx (wrapper) & https://github.com/hexgrad/kokoro
- **Model name:** `kokoro-v1.0.int8.onnx` (~88 MB) + `voices-v1.0.bin` (~27 MB), 54 voices / 8 languages
- **Capability:** J (High-quality neural CPU TTS)
- **Integration method:** Python `kokoro_onnx` (`onnxruntime` CPU/GPU)
- **Hardware requirement:** Runs **near real-time on CPU** (~300 MB RAM; ~88 MB quantized weights). No GPU required.
- **Free status:** 100% Free, offline once weights downloaded.
- **Limitations:** No voice cloning; upstream `hexgrad/kokoro` quiet since Aug 2025 (though `kokoro-onnx` 0.6.1 works cleanly). Does not natively include Indonesian (`id`) voice weights yet (supports EN-US, EN-GB, JA, ZH, ES, FR, HI, IT, PT-BR).
- **License:** **Apache-2.0** (weights) + **MIT** (`kokoro-onnx`) — commercial use unrestricted!
- **Integration priority:** Tier 1 (Primary Local Neural TTS)
- **Research verification date:** `2026-11-29`

#### 22. Piper TTS (`OHF-Voice/piper1-gpl`)
- **Technology name:** Piper TTS
- **Official URL:** https://github.com/OHF-Voice/piper1-gpl
- **GitHub URL:** https://github.com/OHF-Voice/piper1-gpl (replaces archived `rhasspy/piper`)
- **Model name:** VITS ONNX voices (~60–115 MB per voice, 44+ locales)
- **Capability:** J (Fast offline neural TTS)
- **Integration method:** Python `piper-tts` (`1.8.0`) or CLI subprocess
- **Hardware requirement:** Pure CPU, ~150–300 MB RAM, faster than real-time even on Raspberry Pi 5.
- **Free status:** 100% Free offline.
- **Limitations:** License changed from MIT to **GPL-3.0-or-later**; per-voice dataset licenses vary (some datasets non-commercial — verify per voice).
- **License:** GPL-3.0-or-later (engine); per-voice model licenses
- **Integration priority:** Tier 1 (Offline Local Neural TTS alternative)
- **Research verification date:** `2026-11-29`

#### 23. eSpeak NG (`espeakng-loader`)
- **Technology name:** eSpeak NG
- **Official URL:** https://github.com/espeak-ng/espeak-ng
- **GitHub URL:** https://github.com/espeak-ng/espeak-ng & PyPI `espeakng-loader`
- **Model name:** Formant synthesizer (100+ languages including English & Indonesian `id`)
- **Capability:** J (Zero-download, zero-GPU ultra-lightweight offline speech)
- **Integration method:** Direct C shared library via `ctypes` (`espeakng_loader.get_library_path()`) or `espeak-ng` CLI
- **Hardware requirement:** CPU only, <10 MB RAM, 0 MB extra model downloads.
- **Free status:** 100% Free, completely offline.
- **Limitations:** Robotic formant voice quality compared to neural models (Kokoro/Piper/Qwen3-TTS). Ideal guaranteed baseline in Mode A / sandboxed offline environments.
- **License:** GPL-3.0
- **Integration priority:** Tier 1 (Always-Available Built-In Offline Speech Baseline)
- **Research verification date:** `2026-11-29`

#### 24. Qwen3-TTS (Alibaba)
- **Technology name:** Qwen3-TTS
- **Official URL:** https://github.com/QwenLM/Qwen3-TTS
- **GitHub URL:** https://github.com/QwenLM/Qwen3-TTS
- **Model name:** `Qwen3-TTS-0.6B`, `Qwen3-TTS-1.7B` (10 languages)
- **Capability:** J, K (3-second zero-shot voice cloning, streaming)
- **Integration method:** Python `transformers` / vLLM / local server
- **Hardware requirement:** **4–8 GB NVIDIA VRAM** (`0.6B` ~4 GB, `1.7B` ~6–8 GB).
- **Free status:** 100% Free self-hosted.
- **Limitations:** Requires CUDA GPU for real-time speed; voice cloning must enforce explicit user consent & forbid unauthorized impersonation.
- **License:** **Apache-2.0** (code and weights — commercial use permitted).
- **Integration priority:** Tier 1B (Local GPU Cloning & Expressive TTS — Mode B)
- **Research verification date:** `2026-11-29`

#### 25. Coqui TTS (`idiap/coqui-ai-TTS`), F5-TTS, Bark & Chatterbox
- **Coqui TTS (`coqui-tts` 0.28.0):** Maintained by Idiap (`MPL-2.0` code), but **XTTS-v2 weights are non-commercial (CPML)** and original `coqui.ai` domain is dead.
- **F5-TTS (`SWivid/F5-TTS`):** MIT code, **CC-BY-NC-4.0 non-commercial weights**.
- **Bark (`suno-ai/bark`):** MIT code & weights, 4–8 GB VRAM, expressive non-speech tags (`[laughs]`), slower autoregressive inference.
- **Chatterbox (`resemble-ai/chatterbox`):** MIT, **retired in August 2026** (unmaintained).
- **Research verification date:** `2026-11-29`

#### 26. `edge-tts`
- **Technology name:** edge-tts
- **Official URL:** https://pypi.org/project/edge-tts/
- **GitHub URL:** https://github.com/rany2/edge-tts
- **Model name:** Microsoft Edge Read-Aloud neural voices (400+ voices, 100+ languages incl. `id-ID-ArdiNeural`, `id-ID-GadisNeural`)
- **Capability:** J
- **Integration method:** Python async (`edge_tts.Communicate`)
- **Hardware requirement:** Internet connection required (0 local GPU)
- **Free status:** Free wrapper with no API key, **NOT an official Microsoft API**.
- **Limitations:** Unofficial client pretending to be Edge browser; no SLA, subject to Microsoft throttling or breaking changes, custom SSML blocked, and Microsoft speech output terms restrict commercial redistribution.
- **License:** LGPL-3.0 (wrapper)
- **Integration priority:** Tier 3 (Optional Online Free Neural Voice — Marked Unofficial)
- **Research verification date:** `2026-11-29`

---

### L & M. Sound Effects & Background Music

#### 27. Local Procedural Foley, Ambience & Score Synthesizer (Built-In)
- **Technology name:** AI Animation Studio DSP Audio Synth
- **Official URL:** Internal workspace module (`backend/app/providers/audio_providers.py`)
- **Model name:** `procedural-dsp-audio-v1`
- **Capability:** L (Wind, rain, forest, city hum, sci-fi drone, whoosh, impact, chime), M (Mood-reactive harmonic beds & pulses)
- **Integration method:** In-process Python (`numpy` + `wave` + FFmpeg audio filters)
- **Hardware requirement:** CPU only, <20 MB RAM
- **Free status:** 100% Free, offline, zero copyright risk (`CC0 / Procedural`).
- **Limitations:** Synthetic DSP textures rather than acoustic studio recordings or full orchestral compositions.
- **License:** MIT / CC0 output
- **Integration priority:** Tier 1 (Guaranteed Built-In Sound & Score Engine)
- **Research verification date:** `2026-11-29`

#### 28. Freesound API
- **Technology name:** Freesound.org API v2
- **Official URL:** https://freesound.org/docs/api/
- **GitHub URL:** https://github.com/MTG/freesound-api
- **Model name:** Community CC-licensed audio database
- **Capability:** L (Real recorded SFX & foley), M (Loops & ambience)
- **Integration method:** REST (`https://freesound.org/apiv2/search/text/`) with `FREESOUND_API_KEY`
- **Hardware requirement:** Internet + free API token
- **Free status:** Free API tier (~2,000 req/day) for non-commercial use; commercial API license separate.
- **Limitations:** Every sound has its own Creative Commons license (`CC0`, `CC-BY`, `CC-BY-NC`); application MUST record & display license + author attribution per downloaded asset.
- **License:** Mixed CC licenses per clip
- **Integration priority:** Tier 2 (Optional Online SFX Library with License Tracking)
- **Research verification date:** `2026-11-29`

#### 29. Stable Audio Open & AudioCraft (MusicGen / AudioGen)
- **Stable Audio Open (`stabilityai/stable-audio-open-1.0`):** 8+ GB VRAM, up to 47s 44.1 kHz SFX/ambience; trained on CC-licensed Freesound/FMA; **Stability Community License** (free below revenue threshold).
- **AudioCraft / MusicGen (`facebookresearch/audiocraft`):** MIT code, **CC-BY-NC-4.0 non-commercial weights**; 8–16 GB VRAM (`small 300M` / `medium 1.5B`).
- **Integration priority:** Tier 4 (Optional Local GPU Adapter; non-commercial warning on MusicGen)
- **Research verification date:** `2026-11-29`

---

### N. Lip Synchronization

#### 30. Rhubarb Lip Sync
- **Technology name:** Rhubarb Lip Sync
- **Official URL:** https://github.com/DanielSWolf/rhubarb-lip-sync
- **GitHub URL:** https://github.com/DanielSWolf/rhubarb-lip-sync
- **Model name:** PocketSphinx / acoustic phoneme recognizer (A–H + X mouth shapes)
- **Capability:** N (2D sprite/viseme mouth timing JSON/TSV from WAV audio!)
- **Integration method:** Subprocess CLI (`rhubarb -f json input.wav`)
- **Hardware requirement:** **CPU only**, tiny footprint, works great for 2D illustrated animation!
- **Free status:** 100% Free & Open Source.
- **Limitations:** Outputs 2D mouth-shape cue timestamps (needs character mouth sprite overlays); binary must be installed locally.
- **License:** MIT License
- **Integration priority:** Tier 1 (Best Low-Resource 2D Lip-Sync Option)
- **Research verification date:** `2026-11-29`

#### 31. MuseTalk 1.5 & LatentSync 1.6 (GPU Video Lip Sync)
- **MuseTalk (`TMElyralab/MuseTalk`):** **MIT code & commercial-OK weights**, 256×256 face region, ~3.4 GB UNet + VAE + Whisper, NVIDIA GPU (30+ fps on V100).
- **LatentSync 1.6 (`bytedance/LatentSync`):** **Apache-2.0 code / OpenRAIL++ weights**, 512×512 diffusion face sync, 8 GB VRAM (v1.5) / 18 GB VRAM (v1.6).
- **LivePortrait (`KwaiVGI/LivePortrait`):** **MIT**, 512×512 expressive portrait animation, NVIDIA GPU.
- **Wav2Lip (Avoid for commercial):** OSS weights trained on LRS2 are **strictly non-commercial**.
- **Integration priority:** Tier 4 (Optional Local GPU Adapters)
- **Research verification date:** `2026-11-29`

---

### O, P, Q. Video Rendering, Subtitle Generation & Media Editing

#### 32. FFmpeg (Primary Rendering & Editing Engine)
- **Technology name:** FFmpeg (`n9.0.2` verified in workspace via `imageio-ffmpeg`)
- **Official URL:** https://ffmpeg.org
- **GitHub URL:** https://github.com/FFmpeg/FFmpeg
- **Capability:** I (Motion), O (Concatenation, H.264/AAC MP4 render, aspect/fps/resolution scaling), P (Burn-in ASS/SRT subtitles), Q (Trimming, crossfades `xfade`, multi-track audio mixing & ducking)
- **Integration method:** Subprocess CLI (`ffmpeg`)
- **Hardware requirement:** CPU only (very fast H.264 `veryfast`/`medium` presets even on 2 vCPUs).
- **Free status:** 100% Free & Open Source.
- **Limitations:** Static GPL builds (`imageio-ffmpeg` ships `--enable-gpl` with `libx264`) trigger GPL-3.0 redistribution rules if redistributed in closed software; LGPL builds exist using `libopenh264`.
- **License:** LGPL-2.1+ / GPL-3.0
- **Integration priority:** Tier 1 (Core Rendering Engine — Tested & Verified)
- **Research verification date:** `2026-11-29`

#### 33. MoviePy 2.x
- **Technology name:** MoviePy (`2.2.1`)
- **Official URL:** https://zulko.github.io/moviepy/
- **GitHub URL:** https://github.com/Zulko/moviepy
- **Capability:** O, Q (Pythonic compositing wrapper over FFmpeg/Pillow)
- **Integration method:** Python library
- **Hardware requirement:** CPU only (relies on FFmpeg + NumPy + Pillow)
- **Free status:** 100% Free.
- **Limitations:** Volunteer-maintained with infrequent releases; direct FFmpeg filtergraphs provide better memory control and lower overhead on low-RAM hosts.
- **License:** MIT
- **Integration priority:** Tier 4 (Optional auxiliary scripting; direct FFmpeg preferred)
- **Research verification date:** `2026-11-29`

#### 34. `faster-whisper` & `whisper.cpp` (Subtitle Alignment / Speech-to-Text)
- **Technology name:** faster-whisper / whisper.cpp
- **Official URL:** https://github.com/SYSTRAN/faster-whisper & https://github.com/ggml-org/whisper.cpp
- **Model name:** `tiny` (75 MiB), `base` (142 MiB), `small` (466 MiB), `large-v3` (2.9 GiB)
- **Capability:** P (Word/segment-level SRT/VTT timestamps from voice recordings)
- **Integration method:** Python (`faster_whisper` CTranslate2 int8) or CLI (`whisper.cpp` Metal/Vulkan/CPU)
- **Hardware requirement:** `tiny`/`base`/`small` run comfortably on CPU with 1–2 GB RAM; `large-v3` int8 uses ~2.5 GB NVIDIA VRAM or ~3 GB RAM.
- **Free status:** 100% Free.
- **Limitations:** Requires downloading Whisper model weights; for TTS-generated narration/dialogue, our **Script-Timed SRT/VTT Engine** computes exact frame-accurate cues from audio file durations at zero extra memory!
- **License:** MIT License
- **Integration priority:** Tier 1 (Built-In Exact Duration SRT Engine + Optional `faster-whisper` adapter)
- **Research verification date:** `2026-11-29`
