# Deploy Gratis Permanen di Hugging Face Spaces (2 vCPU · 16 GB RAM · $0)

Hugging Face Spaces menyediakan **Docker runtime gratis (16 GB RAM, 2 vCPU)** yang jauh lebih cocok dibanding Vercel Serverless karena mendukung penuh **FFmpeg**, **eSpeak NG**, **Kokoro-82M**, **WebSocket**, dan file video MP4 berukuran besar.

## Langkah Deploy (3 Menit)

1. Buka [huggingface.co/new-space](https://huggingface.co/new-space).
2. Isi:
   - **Space name**: `ai-animation-studio`
   - **License**: `mit`
   - **Select the Space SDK**: pilih **Docker** → **Blank**
   - **Space hardware**: **CPU basic · 2 vCPU · 16 GB (Free)**
3. Upload/push isi repo ini ke Space Anda, pastikan `Dockerfile` memakai isi [`Dockerfile.studio`](../Dockerfile.studio) dan tambahkan header YAML berikut di `README.md` Space Anda:

```yaml
---
title: AI Animation Studio
emoji: 🎬
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
---
```

4. Di **Settings → Variables and secrets** pada Space, tambahkan Variable:
   - `PORT` = `7860`
   - `STUDIO_DATA_DIR` = `/tmp/studio_data` (atau aktifkan Persistent Storage jika berlangganan, atau ekspor proyek lewat tombol **Export JSON** di UI!)
   - *(Opsional)* Tambahkan API key gratis seperti `GEMINI_API_KEY` atau `GROQ_API_KEY` sebagai Space Secrets.

Begitu status berubah menjadi **Running**, AI Animation Studio langsung siap dipakai di `https://<username>-ai-animation-studio.hf.space`!
