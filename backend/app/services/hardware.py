import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

import imageio_ffmpeg

from ..config import DATA_DIR, MODELS_DIR


def get_ffmpeg_executable() -> str:
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def get_ffprobe_executable() -> Optional[str]:
    return shutil.which("ffprobe")


def _detect_ram_stats_gb() -> tuple[float, float]:
    total = 4.0
    avail = 2.0
    try:
        if os.path.exists("/proc/meminfo"):
            info: Dict[str, int] = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as fh:
                for line in fh:
                    parts = line.split()
                    if len(parts) >= 2:
                        info[parts[0].rstrip(":")] = int(parts[1])
            if "MemTotal" in info:
                total = round(info["MemTotal"] / (1024 * 1024), 2)
            if "MemAvailable" in info:
                avail = round(info["MemAvailable"] / (1024 * 1024), 2)
            elif "MemFree" in info:
                avail = round(info["MemFree"] / (1024 * 1024), 2)
            return total, avail
    except Exception:
        pass
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        total = round((pages * page_size) / (1024 ** 3), 2)
        avail = round(total * 0.6, 2)
    except Exception:
        pass
    return total, avail


def _detect_nvidia_gpu() -> Dict[str, Any]:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"has_gpu": False, "gpu_name": None, "vram_gb": 0.0}
    try:
        res = subprocess.run(
            [smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            first = res.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in first.split(",")]
            name = parts[0] if parts else "NVIDIA GPU"
            vram_mb = float(parts[1]) if len(parts) > 1 else 0.0
            return {
                "has_gpu": True,
                "gpu_name": name,
                "vram_gb": round(vram_mb / 1024.0, 2),
            }
    except Exception:
        pass
    return {"has_gpu": False, "gpu_name": None, "vram_gb": 0.0}


def detect_hardware_profile() -> Dict[str, Any]:
    cpu_cores = os.cpu_count() or 2
    total_ram_gb, available_ram_gb = _detect_ram_stats_gb()
    gpu = _detect_nvidia_gpu()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(DATA_DIR)
    disk_free_gb = round(disk.free / (1024 ** 3), 2)

    ffmpeg_exe = None
    ffmpeg_version = None
    try:
        ffmpeg_exe = get_ffmpeg_executable()
        r = subprocess.run([ffmpeg_exe, "-version"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout:
            ffmpeg_version = r.stdout.splitlines()[0].strip()
    except Exception:
        pass

    ffprobe_exe = get_ffprobe_executable()
    blender_exe = shutil.which("blender")
    rhubarb_exe = shutil.which("rhubarb")
    espeak_ready = bool(shutil.which("espeak-ng") or shutil.which("espeak"))
    if not espeak_ready:
        try:
            import espeakng_loader  # type: ignore

            espeak_ready = Path(espeakng_loader.get_library_path()).exists()
        except Exception:
            espeak_ready = False

    kokoro_ready = (MODELS_DIR / "kokoro" / "kokoro-v1.0.int8.onnx").exists() and (
        MODELS_DIR / "kokoro" / "voices-v1.0.bin"
    ).exists()

    if gpu["has_gpu"] and gpu["vram_gb"] >= 8.0:
        recommended_mode = "local_gpu"
    elif total_ram_gb >= 16.0 and cpu_cores >= 6:
        recommended_mode = "hybrid"
    else:
        recommended_mode = "local_low_resource"

    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "arch": platform.machine(),
        "cpu_cores": cpu_cores,
        "ram_gb": total_ram_gb,
        "total_ram_gb": total_ram_gb,
        "available_ram_gb": available_ram_gb,
        "has_gpu": gpu["has_gpu"],
        "gpu_detected": gpu["has_gpu"],
        "gpu_name": gpu["gpu_name"],
        "vram_gb": gpu["vram_gb"],
        "vram_total_gb": gpu["vram_gb"],
        "disk_free_gb": disk_free_gb,
        "ffmpeg_available": bool(ffmpeg_exe),
        "ffmpeg_path": ffmpeg_exe,
        "ffmpeg_version": ffmpeg_version,
        "ffprobe_available": bool(ffprobe_exe),
        "blender_available": bool(blender_exe),
        "blender_path": blender_exe,
        "rhubarb_available": bool(rhubarb_exe),
        "espeak_ng_available": espeak_ready,
        "kokoro_weights_ready": kokoro_ready,
        "recommended_mode": recommended_mode,
        "modes": {
            "local_low_resource": {
                "label": "Mode A: Local Low Resource",
                "max_concurrency": 1,
                "max_concurrent_jobs": 1,
                "default_resolution": "720p",
                "recommended": recommended_mode == "local_low_resource",
                "description": "CPU-safe mode: deterministic/small LLM, layered 2D illustrator, FFmpeg Ken Burns & 2.5D parallax, lightweight local TTS & procedural audio.",
            },
            "local_gpu": {
                "label": "Mode B: Local GPU",
                "max_concurrency": 2,
                "max_concurrent_jobs": 2,
                "default_resolution": "1080p",
                "recommended": recommended_mode == "local_gpu",
                "description": "Uses local Ollama/llama.cpp + ComfyUI (FLUX/SDXL/Wan/LTX) + Kokoro/Qwen3-TTS when GPU & servers are available.",
            },
            "hybrid": {
                "label": "Mode C: Hybrid",
                "max_concurrency": 3,
                "max_concurrent_jobs": 3,
                "default_resolution": "720p",
                "recommended": recommended_mode == "hybrid",
                "description": "Combines configured free cloud APIs (Gemini/Groq/Cloudflare) with local FFmpeg rendering & offline fallbacks.",
            },
        },
    }
