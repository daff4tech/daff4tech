# Installation & Setup Guide

## Prerequisites

- **Python** 3.11+
- **Node.js** 20+ & **npm** 10+ (for building or developing the React frontend)
- **RAM**: 4 GB minimum (Mode A CPU Offline), 8–16 GB+ recommended for local LLMs / ComfyUI / GPU video
- **Disk**: ~2 GB free for Python/Node packages + optional local models (`backend/data` and `models/` are gitignored)

## 1. Quick Local Setup (Zero-Cost Mode A — Offline CPU Ready)

```bash
# 1. Create and activate Python virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install backend dependencies (includes imageio-ffmpeg static FFmpeg binary & espeakng-loader)
pip install --upgrade pip
pip install -r backend/requirements.txt

# 3. Install & build frontend Studio IDE
cd frontend
npm install
npm run build
cd ..

# 4. Run AI Animation Studio (binds 0.0.0.0:8000, serves API + WebSocket + built UI)
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

Or simply run:
```bash
chmod +x scripts/start_studio.sh
./scripts/start_studio.sh
```

## 2. Development Mode (Hot Reload Backend + Frontend)

Terminal 1 (FastAPI API + WebSocket on port `8000`):
```bash
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```

Terminal 2 (Vite React dev server on port `5173`, proxies `/api`, `/media`, `/ws` to `8000`):
```bash
cd frontend
npm run dev
```

## 3. Optional Upgrades (Still $0)

### A. Higher-Quality Neural Voice (`Kokoro-82M` ONNX)
In the **Providers & Hardware** tab, click **"Install Kokoro-82M ONNX (~115 MB)"**, or manually place:
- `kokoro-v1.0.int8.onnx`
- `voices-v1.0.bin`
into `models/kokoro/` (from `github.com/thewh1teagle/kokoro-onnx` releases). Note that corporate/sandbox firewalls blocking `release-assets.githubusercontent.com` will automatically fall back to `espeak_ng` (`libespeak-ng.so`).

### B. Local GPU Inference (Mode B)
1. **Ollama** (`https://ollama.com`, MIT):
   ```bash
   ollama pull qwen2.5:7b-instruct
   ollama serve
   ```
2. **ComfyUI** (`https://github.com/comfyanonymous/ComfyUI`, GPL-3.0):
   Start ComfyUI on `http://127.0.0.1:8188` with a Flux.1 Schnell, SDXL, or Wan 2.1 checkpoint, then click **Test** inside **Providers & Hardware**.
3. **Blender** (`https://www.blender.org`, GPL-3.0):
   Install `blender` on `PATH` for headless 3D render fallback via `blender_cli`.

### C. Official Free Cloud APIs (Mode C — No Credit Card Required)
In **Providers & Hardware**, paste any free key (stored locally in `backend/data/.secrets.json`, masked in all UI responses):
- **Google Gemini API** (`ai.google.dev`)
- **Groq** (`console.groq.com`)
- **OpenRouter `:free` models** (`openrouter.ai`)
- **Cloudflare Workers AI** (`dash.cloudflare.com`, 10,000 Neurons/day for LLMs & FLUX.1 schnell)
- **AI Horde** (`aihorde.net`, works anonymously with key `0000000000`)
- **Freesound API** (`freesound.org/apiv2`, CC SFX attribution tracked automatically)

## 4. Running Automated Tests

```bash
.venv/bin/pytest -v backend/tests/
```
