import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

import httpx

from ..config import FFMPEG_TIMEOUT_SEC
from ..services.hardware import get_ffmpeg_executable
from .base import ProviderDescriptor, ProviderTestResult, VideoGenerationResult, VideoProvider


class ComfyUIVideoProvider(VideoProvider):
    descriptor = ProviderDescriptor(
        provider_id="comfyui_video",
        category="video",
        display_name="ComfyUI Video (Wan 2.1 / LTX-Video / AnimateDiff)",
        tier=1,
        free_status="100% Free Local GPU Self-Hosted",
        license="Apache-2.0 (Wan 2.1/2.2, AnimateDiff) / LTX License / GPL-3.0 (ComfyUI)",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="http://127.0.0.1:8188",
        models=["wan2.1_i2v_480p_14B", "ltx-video-2b-v0.9.5", "animatediff_sd15"],
        default_model="ltx-video-2b-v0.9.5",
        capabilities=["img2vid", "txt2vid"],
        limitations="Requires local ComfyUI with 8–24+ GB NVIDIA VRAM and Wan/LTX/AnimateDiff custom nodes installed.",
        default_enabled=False,
        verification_status="Unverified",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{url}/system_stats")
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code == 200:
                    return ProviderTestResult(True, "online", "ComfyUI video endpoint reachable (verify Wan/LTX nodes loaded)", self.descriptor.models, ms)
                return ProviderTestResult(False, "error", f"HTTP {r.status_code}", latency_ms=ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"ComfyUI Video not reachable at {url}: {exc}")

    async def generate_video(
        self,
        image_path: Path,
        output_path: Path,
        duration_sec: float = 6.0,
        fps: int = 24,
        width: int = 1280,
        height: int = 720,
        motion_preset: str = "ken_burns_in",
        prompt: str = "",
        model: str = "",
        base_url: str = "",
        bg_layer_path: Optional[Path] = None,
        fg_layer_path: Optional[Path] = None,
    ) -> VideoGenerationResult:
        # Verify server is actually reachable; never fabricate success
        test = await self.test_connection(base_url)
        if not test.ok:
            raise RuntimeError(f"ComfyUI Video unavailable: {test.message}")
        raise RuntimeError(
            "ComfyUI Video workflow requires active Wan/LTX node templates configured on the target ComfyUI host. "
            "Switch Animation provider to 'ffmpeg_motion' for immediate CPU Ken Burns / 2.5D parallax animation."
        )


class BlenderCLIProvider(VideoProvider):
    descriptor = ProviderDescriptor(
        provider_id="blender_cli",
        category="video",
        display_name="Blender Headless CLI (2.5D / 3D Camera)",
        tier=1,
        free_status="100% Free Local Open-Source",
        license="GPL-3.0",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="cli://blender",
        models=["blender-eevee-next", "blender-cycles"],
        default_model="blender-cycles",
        capabilities=["25d_camera", "3d_render", "parallax"],
        limitations="Requires Blender binary installed on host PATH.",
        default_enabled=True,
        verification_status="Unverified",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        exe = shutil.which("blender")
        if not exe:
            return ProviderTestResult(False, "unavailable", "Blender executable not found on system PATH")
        try:
            r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=5)
            ver = r.stdout.splitlines()[0].strip() if r.stdout else "Blender detected"
            return ProviderTestResult(True, "online", ver, self.descriptor.models, 5)
        except Exception as exc:
            return ProviderTestResult(False, "error", str(exc))

    async def generate_video(
        self,
        image_path: Path,
        output_path: Path,
        duration_sec: float = 6.0,
        fps: int = 24,
        width: int = 1280,
        height: int = 720,
        motion_preset: str = "parallax_25d",
        prompt: str = "",
        model: str = "",
        base_url: str = "",
        bg_layer_path: Optional[Path] = None,
        fg_layer_path: Optional[Path] = None,
    ) -> VideoGenerationResult:
        exe = shutil.which("blender")
        if not exe:
            raise RuntimeError("Blender executable not installed on PATH")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        frames = max(24, int(round(duration_sec * fps)))
        script = f"""
import bpy, math
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 8
scene.cycles.device = 'CPU'
scene.render.resolution_x = {width}
scene.render.resolution_y = {height}
scene.render.fps = {fps}
scene.frame_start = 1
scene.frame_end = {frames}
scene.render.image_settings.file_format = 'FFMPEG'
scene.render.ffmpeg.format = 'MPEG4'
scene.render.ffmpeg.codec = 'H264'
scene.render.filepath = {str(output_path)!r}

bpy.ops.mesh.primitive_plane_add(size=10, location=(0, 0, 0), rotation=(math.radians(90), 0, 0))
plane = bpy.context.active_object
mat = bpy.data.materials.new('Backdrop')
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get('Principled BSDF')
tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
tex.image = bpy.data.images.load({str(image_path)!r})
mat.node_tree.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
plane.data.materials.append(mat)

bpy.ops.object.light_add(type='SUN', location=(0, -5, 5))
bpy.context.active_object.data.energy = 3.0

bpy.ops.object.camera_add(location=(0, -7.5, 0), rotation=(math.radians(90), 0, 0))
cam = bpy.context.active_object
scene.camera = cam
cam.keyframe_insert(data_path='location', frame=1)
cam.location = (0.45, -6.4, 0.15)
cam.keyframe_insert(data_path='location', frame={frames})
bpy.ops.render.render(animation=True)
"""
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
            tf.write(script)
            py_path = tf.name
        try:
            res = subprocess.run([exe, "--background", "--python", py_path], capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_SEC)
            if res.returncode != 0 or not output_path.exists():
                raise RuntimeError(f"Blender render failed: {res.stderr[-300:]}")
        finally:
            Path(py_path).unlink(missing_ok=True)
        return VideoGenerationResult(
            file_path=output_path,
            width=width,
            height=height,
            duration_sec=duration_sec,
            fps=fps,
            provider_id=self.descriptor.provider_id,
            model_name="blender-cycles",
            motion_mode="blender_3d_camera",
            is_generative_ai=False,
            license_name="GPL-3.0 (Blender Render)",
        )


class FFmpegMotionProvider(VideoProvider):
    """
    Guaranteed $0 CPU motion animation engine.
    Produces functional animated MP4 clips using FFmpeg zoompan, pan, zoom,
    and genuine 2.5D multi-layer parallax compositing when BG/FG PNG layers exist.
    """

    descriptor = ProviderDescriptor(
        provider_id="ffmpeg_motion",
        category="video",
        display_name="FFmpeg Motion & 2.5D Parallax Engine (Built-In)",
        tier=1,
        free_status="100% Free Local Offline",
        license="GPL-3.0 / LGPL-2.1+ (FFmpeg static binary)",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="cli://ffmpeg",
        models=["parallax_25d", "ken_burns_in", "ken_burns_out", "pan_lr", "pan_rl", "tilt_up"],
        default_model="parallax_25d",
        capabilities=["ken_burns", "pan", "zoom", "parallax_25d", "transitions", "offline"],
        limitations="Applies camera/layer motion to illustrated or generated images; does not synthesize generative AI limb video.",
        default_enabled=True,
        verification_status="Tested",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        exe = get_ffmpeg_executable()
        try:
            r = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0:
                first_line = r.stdout.splitlines()[0] if r.stdout else "FFmpeg OK"
                return ProviderTestResult(True, "online", first_line, self.descriptor.models, 3)
            return ProviderTestResult(False, "error", r.stderr[:200])
        except Exception as exc:
            return ProviderTestResult(False, "unavailable", str(exc))

    async def generate_video(
        self,
        image_path: Path,
        output_path: Path,
        duration_sec: float = 6.0,
        fps: int = 24,
        width: int = 1280,
        height: int = 720,
        motion_preset: str = "parallax_25d",
        prompt: str = "",
        model: str = "",
        base_url: str = "",
        bg_layer_path: Optional[Path] = None,
        fg_layer_path: Optional[Path] = None,
    ) -> VideoGenerationResult:
        ffmpeg = get_ffmpeg_executable()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        frames = max(24, int(round(duration_sec * fps)))
        preset = motion_preset or model or "parallax_25d"

        # If we have separate background + transparent foreground layers and parallax requested:
        if preset == "parallax_25d" and bg_layer_path and fg_layer_path and bg_layer_path.exists() and fg_layer_path.exists():
            # Background zooms slowly & drifts left; foreground zooms slightly faster & drifts right for real 2.5D depth!
            up_w = int(width * 1.16)
            up_h = int(height * 1.16)
            fg_w = int(width * 1.10)
            fg_h = int(height * 1.10)
            filter_complex = (
                f"[0:v]scale={up_w}:{up_h}:force_original_aspect_ratio=increase,crop={up_w}:{up_h}[bg_s];"
                f"[1:v]format=rgba,scale={fg_w}:{fg_h}:force_original_aspect_ratio=increase,crop={fg_w}:{fg_h}[fg_s];"
                f"[bg_s]crop={width}:{height}:x='(iw-{width})*t/{duration_sec:.3f}':y='(ih-{height})/2'[bg_pan];"
                f"[fg_s]crop={width}:{height}:x='(iw-{width})*(1-t/{duration_sec:.3f})':y='(ih-{height})*(0.65-0.3*t/{duration_sec:.3f})'[fg_pan];"
                f"[bg_pan][fg_pan]overlay=0:0:shortest=1,format=yuv420p[vout]"
            )
            cmd = [
                ffmpeg,
                "-y",
                "-loop",
                "1",
                "-t",
                f"{duration_sec:.3f}",
                "-i",
                str(bg_layer_path),
                "-loop",
                "1",
                "-t",
                f"{duration_sec:.3f}",
                "-i",
                str(fg_layer_path),
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                str(output_path),
            ]
            actual_mode = "parallax_25d"
        else:
            # Smooth zoompan / pan / tilt over single image (pre-scale 1.25x for crisp subpixel zoompan)
            zoom_w = width * 2
            zoom_h = height * 2
            if preset == "ken_burns_out":
                zp = f"zoompan=z='if(lte(on,1),1.22,max(1.001,zoom-0.0014))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
                actual_mode = "ken_burns_out"
            elif preset == "pan_lr":
                zp = f"zoompan=z='1.18':x='(iw-iw/zoom)*on/{frames}':y='(ih-ih/zoom)/2':d={frames}:s={width}x{height}:fps={fps}"
                actual_mode = "pan_lr"
            elif preset == "pan_rl":
                zp = f"zoompan=z='1.18':x='(iw-iw/zoom)*(1-on/{frames})':y='(ih-ih/zoom)/2':d={frames}:s={width}x{height}:fps={fps}"
                actual_mode = "pan_rl"
            elif preset == "tilt_up":
                zp = f"zoompan=z='1.18':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*(1-on/{frames})':d={frames}:s={width}x{height}:fps={fps}"
                actual_mode = "tilt_up"
            else:
                zp = f"zoompan=z='min(zoom+0.0014,1.22)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
                actual_mode = "ken_burns_in"

            vf = f"scale={zoom_w}:{zoom_h}:force_original_aspect_ratio=increase,crop={zoom_w}:{zoom_h},{zp},format=yuv420p"
            cmd = [
                ffmpeg,
                "-y",
                "-loop",
                "1",
                "-i",
                str(image_path),
                "-vf",
                vf,
                "-t",
                f"{duration_sec:.3f}",
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                str(output_path),
            ]

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_SEC)
        if res.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError(f"FFmpeg motion failed: {res.stderr[-400:]}")

        return VideoGenerationResult(
            file_path=output_path,
            width=width,
            height=height,
            duration_sec=duration_sec,
            fps=fps,
            provider_id=self.descriptor.provider_id,
            model_name=actual_mode,
            motion_mode=actual_mode,
            is_generative_ai=False,
            license_name="Project Generated (FFmpeg Motion)",
        )
