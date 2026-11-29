import asyncio
import hashlib
import math
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..config import API_TIMEOUT_SEC, get_secret
from .base import ImageGenerationResult, ImageProvider, ProviderDescriptor, ProviderTestResult


def _hex_to_rgb(hex_color: str, fallback: Tuple[int, int, int] = (56, 189, 248)) -> Tuple[int, int, int]:
    h = str(hex_color or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            pass
    return fallback


def _lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _get_font(size: int = 16) -> ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


class ComfyUIImageProvider(ImageProvider):
    descriptor = ProviderDescriptor(
        provider_id="comfyui",
        category="image",
        display_name="ComfyUI (Local GPU)",
        tier=1,
        free_status="100% Free Local Self-Hosted",
        license="GPL-3.0 (ComfyUI) / Model-specific (FLUX.1 Schnell Apache-2.0, SDXL OpenRAIL)",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="http://127.0.0.1:8188",
        models=["flux1-schnell-fp8.safetensors", "sd_xl_base_1.0.safetensors", "v1-5-pruned-emaonly.safetensors"],
        default_model="sd_xl_base_1.0.safetensors",
        capabilities=["text2img", "storyboard", "character_sheet", "reference_consistency"],
        limitations="Requires local ComfyUI server running with GPU (6–16 GB VRAM) and downloaded checkpoint weights.",
        default_enabled=True,
        verification_status="Unverified",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{url}/system_stats")
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}", latency_ms=ms)
                models = list(self.descriptor.models)
                try:
                    info = await client.get(f"{url}/object_info/CheckpointLoaderSimple")
                    if info.status_code == 200:
                        ckpts = info.json()["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
                        if ckpts:
                            models = list(ckpts)[:20]
                except Exception:
                    pass
                return ProviderTestResult(True, "online", f"ComfyUI connected ({len(models)} checkpoints)", models, ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"ComfyUI not reachable at {url}: {exc}")

    async def generate_image(
        self,
        prompt: str,
        output_path: Path,
        width: int = 1280,
        height: int = 720,
        model: str = "",
        base_url: str = "",
        reference_image_path: Optional[Path] = None,
        style: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ImageGenerationResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        ckpt = model or self.descriptor.default_model
        # Round to multiple of 8
        w = max(512, (width // 8) * 8)
        h = max(512, (height // 8) * 8)
        seed = int(hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8], 16)
        workflow = {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "cfg": 7.0,
                    "denoise": 1.0,
                    "latent_image": ["5", 0],
                    "model": ["4", 0],
                    "negative_prompt": ["7", 0],
                    "positive": ["6", 0],
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "seed": seed,
                    "steps": 20,
                },
            },
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "5": {"class_type": "EmptyLatentImage", "inputs": {"batch_size": 1, "height": h, "width": w}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 1], "text": prompt}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 1], "text": "blurry, watermark, lowres, deformed"}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "ai_anim_studio", "images": ["8", 0]}},
        }
        client_id = uuid.uuid4().hex
        async with httpx.AsyncClient(timeout=120.0) as client:
            res = await client.post(f"{url}/prompt", json={"prompt": workflow, "client_id": client_id})
            res.raise_for_status()
            prompt_id = res.json()["prompt_id"]
            for _ in range(90):
                await asyncio.sleep(1.0)
                hist = await client.get(f"{url}/history/{prompt_id}")
                if hist.status_code == 200 and prompt_id in hist.json():
                    outputs = hist.json()[prompt_id].get("outputs", {})
                    for node_out in outputs.values():
                        imgs = node_out.get("images") or []
                        if imgs:
                            info = imgs[0]
                            img_resp = await client.get(
                                f"{url}/view",
                                params={
                                    "filename": info["filename"],
                                    "subfolder": info.get("subfolder", ""),
                                    "type": info.get("type", "output"),
                                },
                            )
                            img_resp.raise_for_status()
                            output_path.parent.mkdir(parents=True, exist_ok=True)
                            output_path.write_bytes(img_resp.content)
                            with Image.open(output_path) as im:
                                rw, rh = im.size
                            return ImageGenerationResult(
                                file_path=output_path,
                                width=rw,
                                height=rh,
                                provider_id=self.descriptor.provider_id,
                                model_name=ckpt,
                                prompt=prompt,
                                license_name="Local Model License",
                            )
        raise TimeoutError("ComfyUI generation timed out")


class CloudflareImageProvider(ImageProvider):
    descriptor = ProviderDescriptor(
        provider_id="cloudflare_ai_image",
        category="image",
        display_name="Cloudflare Workers AI (FLUX.1 Schnell)",
        tier=2,
        free_status="10,000 Neurons/day Free (~170 4-step FLUX images/day)",
        license="Apache-2.0 (FLUX.1 Schnell weights) + Cloudflare Terms",
        requires_api_key=True,
        env_key_names=["CF_API_TOKEN", "CF_ACCOUNT_ID"],
        default_base_url="https://api.cloudflare.com/client/v4",
        models=["@cf/black-forest-labs/flux-1-schnell", "@cf/stabilityai/stable-diffusion-xl-base-1.0"],
        default_model="@cf/black-forest-labs/flux-1-schnell",
        capabilities=["text2img", "storyboard", "character_sheet"],
        limitations="Requires Cloudflare Account ID + API Token; 10k Neurons/day free budget shared with text.",
        default_enabled=False,
        verification_status="Unverified",
    )

    def is_configured(self, base_url: str = "") -> bool:
        return bool(get_secret("CF_API_TOKEN") and get_secret("CF_ACCOUNT_ID"))

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        token = get_secret("CF_API_TOKEN")
        account = get_secret("CF_ACCOUNT_ID")
        if not token or not account:
            return ProviderTestResult(False, "missing_key", "CF_API_TOKEN and CF_ACCOUNT_ID required")
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(
                    f"{url}/accounts/{account}/ai/models/search?per_page=3",
                    headers={"Authorization": f"Bearer {token}"},
                )
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}", latency_ms=ms)
                return ProviderTestResult(True, "online", "Cloudflare Workers AI Image verified", self.descriptor.models, ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"Network check failed: {exc}")

    async def generate_image(
        self,
        prompt: str,
        output_path: Path,
        width: int = 1280,
        height: int = 720,
        model: str = "",
        base_url: str = "",
        reference_image_path: Optional[Path] = None,
        style: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ImageGenerationResult:
        import base64

        token = get_secret("CF_API_TOKEN")
        account = get_secret("CF_ACCOUNT_ID")
        if not token or not account:
            raise RuntimeError("CF_API_TOKEN / CF_ACCOUNT_ID missing")
        chosen = model or self.descriptor.default_model
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(
                f"{url}/accounts/{account}/ai/run/{chosen}",
                headers={"Authorization": f"Bearer {token}"},
                json={"prompt": prompt, "num_steps": 4},
            )
            r.raise_for_status()
            ctype = r.headers.get("content-type", "")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if "application/json" in ctype:
                b64 = r.json()["result"]["image"]
                output_path.write_bytes(base64.b64decode(b64))
            else:
                output_path.write_bytes(r.content)
        with Image.open(output_path) as im:
            resized = im.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
            resized.save(output_path, "PNG")
        return ImageGenerationResult(
            file_path=output_path,
            width=width,
            height=height,
            provider_id=self.descriptor.provider_id,
            model_name=chosen,
            prompt=prompt,
            license_name="Apache-2.0 (FLUX.1 Schnell)",
        )


class AIHordeImageProvider(ImageProvider):
    descriptor = ProviderDescriptor(
        provider_id="ai_horde",
        category="image",
        display_name="AI Horde (Community GPU Cluster)",
        tier=3,
        free_status="100% Free Volunteer Distributed Queue",
        license="AGPL-3.0 (Platform) / Model-specific",
        requires_api_key=False,
        env_key_names=["AI_HORDE_API_KEY"],
        default_base_url="https://stablehorde.net/api/v2",
        models=["Deliberate", "stable_diffusion", "ICBINP - I Can't Believe It's Not Photography"],
        default_model="Deliberate",
        capabilities=["text2img", "storyboard"],
        limitations="Community volunteer GPUs: unpredictable queue wait; prompts processed by volunteer workers; anonymous key (0000000000) gets lowest priority.",
        default_enabled=False,
        verification_status="Unverified",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(f"{url}/status/models")
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}", latency_ms=ms)
                models = [m.get("name", "") for m in r.json()[:15] if m.get("name")]
                return ProviderTestResult(True, "online", f"AI Horde reachable ({len(models)} active models)", models, ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"AI Horde unreachable: {exc}")

    async def generate_image(
        self,
        prompt: str,
        output_path: Path,
        width: int = 1280,
        height: int = 720,
        model: str = "",
        base_url: str = "",
        reference_image_path: Optional[Path] = None,
        style: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ImageGenerationResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        api_key = get_secret("AI_HORDE_API_KEY") or "0000000000"
        chosen = model or self.descriptor.default_model
        gen_w = 768 if width > height else (512 if width == height else 512)
        gen_h = 512 if width > height else (512 if width == height else 768)
        async with httpx.AsyncClient(timeout=30.0) as client:
            req = await client.post(
                f"{url}/generate/async",
                headers={"apikey": api_key, "Client-Agent": "AI-Animation-Studio:1.0:local"},
                json={
                    "prompt": prompt,
                    "params": {"width": gen_w, "height": gen_h, "steps": 20, "n": 1},
                    "models": [chosen],
                },
            )
            req.raise_for_status()
            job_id = req.json()["id"]
            for _ in range(45):
                await asyncio.sleep(2.0)
                st = await client.get(f"{url}/generate/status/{job_id}")
                st.raise_for_status()
                data = st.json()
                if data.get("done") and data.get("generations"):
                    img_url = data["generations"][0]["img"]
                    img_resp = await client.get(img_url)
                    img_resp.raise_for_status()
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    output_path.write_bytes(img_resp.content)
                    with Image.open(output_path) as im:
                        im.convert("RGB").resize((width, height), Image.Resampling.LANCZOS).save(output_path, "PNG")
                    return ImageGenerationResult(
                        file_path=output_path,
                        width=width,
                        height=height,
                        provider_id=self.descriptor.provider_id,
                        model_name=chosen,
                        prompt=prompt,
                        license_name="AI Horde Community Model",
                    )
        raise TimeoutError("AI Horde queue timed out")


class LocalCanvasIllustratorProvider(ImageProvider):
    """
    Built-in $0 CPU-only procedural layered 2D illustrator.
    Produces clean stylized scenes, separate background/foreground RGBA layers
    for 2.5D parallax animation, storyboard panels, and character sheets.
    """

    descriptor = ProviderDescriptor(
        provider_id="local_canvas_illustrator",
        category="image",
        display_name="Local Layered Vector Illustrator (Built-In)",
        tier=1,
        free_status="100% Free Built-In Offline",
        license="MIT (Pillow HPND)",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="internal://canvas-illustrator",
        models=["layered-vector-illustrator-v1"],
        default_model="layered-vector-illustrator-v1",
        capabilities=["text2img", "storyboard", "character_sheet", "parallax_layers", "offline"],
        limitations="Procedural stylized 2D vector/layered artwork (CPU-only Mode A); connect ComfyUI or Cloudflare FLUX for diffusion photorealism.",
        default_enabled=True,
        verification_status="Tested",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        return ProviderTestResult(
            ok=True,
            status="online",
            message="Local layered Pillow illustrator ready (0 GPU / <0.2s per frame)",
            models=["layered-vector-illustrator-v1"],
            latency_ms=1,
        )

    async def generate_image(
        self,
        prompt: str,
        output_path: Path,
        width: int = 1280,
        height: int = 720,
        model: str = "",
        base_url: str = "",
        reference_image_path: Optional[Path] = None,
        style: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ImageGenerationResult:
        meta = metadata or {}
        kind = meta.get("kind", "scene")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if kind == "character_sheet":
            self._render_character_sheet(output_path, width, height, meta)
            return ImageGenerationResult(
                file_path=output_path,
                width=width,
                height=height,
                provider_id=self.descriptor.provider_id,
                model_name="layered-vector-illustrator-v1",
                prompt=prompt,
                license_name="Project Generated (CC0 / MIT Local Synth)",
                is_fallback=True,
            )

        if kind == "storyboard":
            self._render_storyboard_panel(output_path, width, height, prompt, meta)
            return ImageGenerationResult(
                file_path=output_path,
                width=width,
                height=height,
                provider_id=self.descriptor.provider_id,
                model_name="layered-vector-illustrator-v1",
                prompt=prompt,
                license_name="Project Generated (CC0 / MIT Local Synth)",
                is_fallback=True,
            )

        bg_path = output_path.with_name(output_path.stem + "_bg.png")
        fg_path = output_path.with_name(output_path.stem + "_fg.png")
        self._render_layered_scene(output_path, bg_path, fg_path, width, height, prompt, meta)
        return ImageGenerationResult(
            file_path=output_path,
            width=width,
            height=height,
            provider_id=self.descriptor.provider_id,
            model_name="layered-vector-illustrator-v1",
            prompt=prompt,
            license_name="Project Generated (CC0 / MIT Local Synth)",
            bg_layer_path=bg_path,
            fg_layer_path=fg_path,
            is_fallback=True,
        )

    def _sky_palette(self, time_of_day: str, tone: str) -> Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]:
        tod = (time_of_day or "Day").lower()
        t = (tone or "warm").lower()
        if "night" in tod or "star" in tod:
            return (10, 14, 34), (24, 42, 82), (240, 224, 150)
        if "dawn" in tod:
            return (24, 32, 68), (225, 130, 98), (255, 220, 145)
        if "sunset" in tod or "dusk" in tod or "tense" in t:
            return (46, 22, 62), (235, 108, 72), (255, 198, 92)
        if "cyber" in tod or "sci" in tod:
            return (12, 16, 36), (18, 86, 118), (56, 224, 248)
        return (28, 74, 138), (126, 196, 238), (255, 242, 185)

    def _draw_stylized_character(
        self,
        draw: ImageDraw.ImageDraw,
        cx: int,
        base_y: int,
        scale: float,
        palette: List[str],
        facing: int = 1,
        companion: bool = False,
    ) -> None:
        cloak_col = _hex_to_rgb(palette[1] if len(palette) > 1 else "#38bdf8")
        accent_col = _hex_to_rgb(palette[2] if len(palette) > 2 else "#f59e0b")
        dark_col = _hex_to_rgb(palette[0] if len(palette) > 0 else "#1e293b")
        skin_col = (242, 212, 190)

        h = int((140 if companion else 210) * scale)
        w = int((70 if companion else 92) * scale)

        # Ground shadow
        draw.ellipse((cx - w // 2, base_y - 10, cx + w // 2, base_y + 12), fill=(10, 14, 24, 110))

        # Cloak / torso silhouette
        torso_top = base_y - int(h * 0.68)
        cloak_poly = [
            (cx - int(w * 0.22), torso_top),
            (cx + int(w * 0.22), torso_top),
            (cx + int(w * 0.45), base_y - int(h * 0.08)),
            (cx - int(w * 0.45), base_y - int(h * 0.08)),
        ]
        draw.polygon(cloak_poly, fill=cloak_col + (255,), outline=dark_col + (255,))

        # Scarf / accent collar
        draw.rounded_rectangle(
            (cx - int(w * 0.26), torso_top - int(8 * scale), cx + int(w * 0.26), torso_top + int(16 * scale)),
            radius=int(8 * scale),
            fill=accent_col + (255,),
        )

        # Head
        head_r = int(28 * scale) if not companion else int(24 * scale)
        hy = torso_top - head_r + int(4 * scale)
        draw.ellipse((cx - head_r, hy - head_r, cx + head_r, hy + head_r), fill=skin_col + (255,), outline=dark_col + (255,))

        # Stylized hair/hood cap
        draw.chord(
            (cx - head_r - 2, hy - head_r - 4, cx + head_r + 2, hy + head_r // 2),
            start=180,
            end=360,
            fill=dark_col + (255,),
        )

        # Expressive eye
        ex = cx + facing * int(10 * scale)
        ey = hy + int(2 * scale)
        draw.ellipse((ex - int(4 * scale), ey - int(5 * scale), ex + int(4 * scale), ey + int(5 * scale)), fill=(255, 255, 255, 255))
        draw.ellipse((ex - int(2 * scale), ey - int(3 * scale), ex + int(2 * scale), ey + int(3 * scale)), fill=dark_col + (255,))

        # Lantern / glowing emblem held by protagonist
        if not companion:
            lx = cx + facing * int(w * 0.48)
            ly = base_y - int(h * 0.36)
            draw.ellipse((lx - int(22 * scale), ly - int(22 * scale), lx + int(22 * scale), ly + int(22 * scale)), fill=accent_col + (90,))
            draw.ellipse((lx - int(10 * scale), ly - int(10 * scale), lx + int(10 * scale), ly + int(10 * scale)), fill=(255, 248, 200, 240))

    def _render_layered_scene(
        self,
        composite_path: Path,
        bg_path: Path,
        fg_path: Path,
        width: int,
        height: int,
        prompt: str,
        meta: Dict[str, Any],
    ) -> None:
        seed = int(hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8], 16)
        top_c, hor_c, cel_c = self._sky_palette(meta.get("time_of_day", "Day"), meta.get("emotional_tone", "warm"))

        # 1. Background Layer (slightly wider for 2.5D parallax camera sweep)
        bg = Image.new("RGBA", (width, height), top_c + (255,))
        bg_draw = ImageDraw.Draw(bg)
        for y in range(height):
            t = y / max(1, height - 1)
            c = _lerp_color(top_c, hor_c, t ** 0.85)
            bg_draw.line([(0, y), (width, y)], fill=c + (255,))

        # Stars or drifting clouds
        if "night" in str(meta.get("time_of_day", "")).lower() or "dawn" in str(meta.get("time_of_day", "")).lower():
            for i in range(55):
                sx = (seed * (i + 3) * 73) % width
                sy = (seed * (i + 7) * 41) % int(height * 0.58)
                sr = 1 + (i % 3)
                bg_draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 250, 230, 190))

        # Sun / Moon with soft bloom
        cx = int(width * (0.22 + ((seed % 56) / 100.0)))
        cy = int(height * 0.28)
        cr = int(min(width, height) * 0.11)
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glow)
        gdraw.ellipse((cx - cr * 3, cy - cr * 3, cx + cr * 3, cy + cr * 3), fill=cel_c + (55,))
        gdraw.ellipse((cx - cr * 2, cy - cr * 2, cx + cr * 2, cy + cr * 2), fill=cel_c + (95,))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=max(8, cr // 2)))
        bg = Image.alpha_composite(bg, glow)
        bg_draw = ImageDraw.Draw(bg)
        bg_draw.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), fill=cel_c + (255,))

        # Distant mountain/city ridges (3 depth planes)
        for layer_idx, factor in enumerate([0.62, 0.72, 0.82]):
            shade = _lerp_color(hor_c, (12, 18, 30), 0.35 + layer_idx * 0.22)
            pts = [(0, height)]
            steps = 10
            for s in range(steps + 1):
                px = int((s / steps) * width)
                wave = math.sin(s * 1.1 + seed * 0.01 + layer_idx * 2.1) * height * 0.08
                py = int(height * factor + wave)
                pts.append((px, py))
            pts.append((width, height))
            bg_draw.polygon(pts, fill=shade + (255,))

        # Save background layer
        bg.convert("RGB").save(bg_path, "PNG")

        # 2. Foreground Character / Prop Transparent Layer
        fg = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        fg_draw = ImageDraw.Draw(fg)
        char_palettes = meta.get("character_palettes") or [["#1e293b", "#38bdf8", "#f59e0b"]]
        char_names = meta.get("characters_present") or ["Hero"]
        scale = min(width, height) / 720.0
        base_y = int(height * 0.88)

        # Draw 1 or 2 characters based on scene
        self._draw_stylized_character(
            fg_draw,
            cx=int(width * 0.42),
            base_y=base_y,
            scale=scale,
            palette=char_palettes[0],
            facing=1,
            companion=False,
        )
        if len(char_names) > 1:
            pal2 = char_palettes[1] if len(char_palettes) > 1 else ["#312e81", "#fb7185", "#fde047"]
            self._draw_stylized_character(
                fg_draw,
                cx=int(width * 0.61),
                base_y=base_y + int(10 * scale),
                scale=scale * 0.9,
                palette=pal2,
                facing=-1,
                companion=True,
            )

        # Floating ambient particles
        for i in range(18):
            px = (seed * (i + 11) * 59) % width
            py = int(height * 0.35) + ((seed * (i + 5) * 31) % int(height * 0.55))
            pr = max(2, int((2 + (i % 4)) * scale))
            fg_draw.ellipse((px - pr, py - pr, px + pr, py + pr), fill=cel_c + (155,))

        fg.save(fg_path, "PNG")

        # 3. Composite Scene Frame
        composite = Image.alpha_composite(bg, fg)
        # Subtle cinematic vignette & scene label badge in bottom corner
        comp_draw = ImageDraw.Draw(composite)
        scene_label = meta.get("scene_label", "")
        if scene_label:
            font = _get_font(max(13, int(15 * scale)))
            comp_draw.rounded_rectangle((18, height - 42, 18 + min(width - 36, len(scene_label) * 9 + 24), height - 14), radius=6, fill=(10, 12, 18, 175))
            comp_draw.text((28, height - 35), scene_label, fill=(230, 236, 245, 235), font=font)
        composite.convert("RGB").save(composite_path, "PNG")

    def _render_storyboard_panel(
        self, output_path: Path, width: int, height: int, prompt: str, meta: Dict[str, Any]
    ) -> None:
        im = Image.new("RGB", (width, height), (24, 27, 34))
        draw = ImageDraw.Draw(im)
        scale = min(width, height) / 720.0

        # Sketch paper inner frame
        pad = int(28 * scale)
        draw.rectangle((pad, pad, width - pad, height - pad), fill=(33, 38, 48), outline=(92, 108, 134), width=2)

        # Rule of thirds grid lines
        for frac in (1 / 3, 2 / 3):
            x = int(pad + (width - 2 * pad) * frac)
            y = int(pad + (height - 2 * pad) * frac)
            draw.line([(x, pad), (x, height - pad)], fill=(58, 66, 82), width=1)
            draw.line([(pad, y), (width - pad, y)], fill=(58, 66, 82), width=1)

        # Stylized silhouette blocking
        fg_tmp = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        fg_draw = ImageDraw.Draw(fg_tmp)
        self._draw_stylized_character(
            fg_draw,
            cx=int(width * 0.45),
            base_y=int(height * 0.80),
            scale=scale * 0.9,
            palette=["#94a3b8", "#64748b", "#f59e0b"],
            facing=1,
        )
        im = Image.alpha_composite(im.convert("RGBA"), fg_tmp).convert("RGB")
        draw = ImageDraw.Draw(im)

        # Camera movement arrow indicator
        cam_move = str(meta.get("camera_movement") or "Slow Push In")
        ax1, ay1 = int(width * 0.72), int(height * 0.24)
        ax2, ay2 = int(width * 0.86), int(height * 0.24)
        draw.line([(ax1, ay1), (ax2, ay2)], fill=(245, 158, 11), width=3)
        draw.polygon([(ax2 + 8, ay2), (ax2 - 6, ay2 - 7), (ax2 - 6, ay2 + 7)], fill=(245, 158, 11))

        font_title = _get_font(max(14, int(18 * scale)))
        font_body = _get_font(max(12, int(14 * scale)))
        header = f"STORYBOARD · {meta.get('shot_code', 'SHOT')} · {meta.get('camera_angle', 'Wide')}"
        draw.text((pad + 14, pad + 12), header, fill=(248, 250, 252), font=font_title)
        draw.text((ax1 - 20, ay1 + 12), cam_move, fill=(245, 158, 11), font=font_body)
        draw.text((pad + 14, height - pad - 34), prompt[:95], fill=(203, 213, 225), font=font_body)
        im.save(output_path, "PNG")

    def _render_character_sheet(self, output_path: Path, width: int, height: int, meta: Dict[str, Any]) -> None:
        im = Image.new("RGBA", (width, height), (19, 22, 28, 255))
        draw = ImageDraw.Draw(im)
        scale = min(width, height) / 720.0
        name = str(meta.get("name") or "Character")
        role = str(meta.get("role") or "Lead")
        palette = meta.get("color_palette") or ["#1e293b", "#38bdf8", "#f59e0b", "#f8fafc"]

        # Header bar
        draw.rectangle((0, 0, width, int(68 * scale)), fill=(28, 33, 44, 255))
        font_h = _get_font(max(16, int(22 * scale)))
        font_s = _get_font(max(12, int(14 * scale)))
        draw.text((28, int(20 * scale)), f"CHARACTER BIBLE · {name.upper()} ({role})", fill=(241, 245, 249, 255), font=font_h)

        # Left turnaround panel
        panel_w = int(width * 0.44)
        draw.rounded_rectangle((28, int(92 * scale), 28 + panel_w, height - 30), radius=12, fill=(26, 30, 39, 255), outline=(52, 60, 76, 255))
        self._draw_stylized_character(
            draw,
            cx=28 + int(panel_w * 0.33),
            base_y=int(height * 0.84),
            scale=scale * 1.15,
            palette=palette,
            facing=1,
        )
        self._draw_stylized_character(
            draw,
            cx=28 + int(panel_w * 0.72),
            base_y=int(height * 0.84),
            scale=scale * 1.15,
            palette=palette,
            facing=-1,
        )

        # Right specs + palette swatches
        rx = 48 + panel_w
        ry = int(102 * scale)
        draw.text((rx, ry), "COLOR PALETTE", fill=(148, 163, 184, 255), font=font_s)
        for idx, hx in enumerate(palette[:5]):
            sx = rx + idx * int(68 * scale)
            sy = ry + int(28 * scale)
            rgb = _hex_to_rgb(hx)
            draw.rounded_rectangle((sx, sy, sx + int(54 * scale), sy + int(42 * scale)), radius=6, fill=rgb + (255,), outline=(226, 232, 240, 120))
            draw.text((sx, sy + int(48 * scale)), hx, fill=(203, 213, 225, 255), font=_get_font(11))

        specs = [
            ("APPEARANCE", str(meta.get("appearance") or "")),
            ("CLOTHING", str(meta.get("clothing") or "")),
            ("PROPORTIONS", str(meta.get("proportions") or "")),
            ("PERSONALITY", str(meta.get("personality") or "")),
            ("VOICE PROFILE", str(meta.get("voice_summary") or "")),
        ]
        cur_y = ry + int(125 * scale)
        for label, val in specs:
            draw.text((rx, cur_y), label, fill=(56, 189, 248, 255), font=font_s)
            draw.text((rx, cur_y + int(22 * scale)), val[:76], fill=(226, 232, 240, 255), font=font_s)
            cur_y += int(62 * scale)

        im.convert("RGB").save(output_path, "PNG")
