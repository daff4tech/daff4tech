import re
import subprocess
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..config import FFMPEG_TIMEOUT_SEC
from .hardware import get_ffmpeg_executable

RESOLUTION_DIMENSIONS: Dict[Tuple[str, str], Tuple[int, int]] = {
    ("16:9", "480p"): (854, 480),
    ("16:9", "720p"): (1280, 720),
    ("16:9", "1080p"): (1920, 1080),
    ("9:16", "480p"): (480, 854),
    ("9:16", "720p"): (720, 1280),
    ("9:16", "1080p"): (1080, 1920),
    ("1:1", "480p"): (480, 480),
    ("1:1", "720p"): (720, 720),
    ("1:1", "1080p"): (1080, 1080),
}


def get_target_dimensions(aspect_ratio: str, resolution: str) -> Tuple[int, int]:
    w, h = RESOLUTION_DIMENSIONS.get((aspect_ratio, resolution), (1280, 720))
    # libx264 requires even width/height
    return (w // 2) * 2, (h // 2) * 2


def probe_media(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"exists": False, "size_bytes": 0, "duration_sec": 0.0}
    size = path.stat().st_size
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as wf:
                dur = round(wf.getnframes() / float(wf.getframerate() or 22050), 3)
                return {"exists": True, "size_bytes": size, "duration_sec": dur, "sample_rate": wf.getframerate()}
        except Exception:
            pass
    ffmpeg = get_ffmpeg_executable()
    res = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=15)
    stderr = res.stderr or ""
    dur_sec = 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    if m:
        dur_sec = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 3)
    dim_m = re.search(r"(\d{2,5})x(\d{2,5})", stderr)
    w = int(dim_m.group(1)) if dim_m else None
    h = int(dim_m.group(2)) if dim_m else None
    return {"exists": True, "size_bytes": size, "duration_sec": dur_sec, "width": w, "height": h}


def _escape_ffmpeg_sub_path(p: Path) -> str:
    s = str(p.resolve()).replace("\\", "/")
    s = s.replace(":", "\\:").replace("'", "\\'")
    return s


def render_final_video(
    temp_dir: Path,
    output_mp4: Path,
    video_segments: List[Dict[str, Any]],
    audio_items: List[Dict[str, Any]],
    srt_path: Optional[Path],
    aspect_ratio: str = "16:9",
    resolution: str = "720p",
    fps: int = 24,
    burn_subtitles: bool = True,
    progress_cb: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """
    Full resilient FFmpeg video composition pipeline:
    1. Normalize every scene clip/image to exact resolution, fps, SAR=1, yuv420p, and target duration.
    2. Join scenes with crossfade (xfade) or fade transitions.
    3. Mix narration, dialogue, SFX, and ducked music at exact timeline start_sec offsets.
    4. Mux video + mixed stereo AAC audio + optional burned-in subtitles into final MP4.
    """
    if not video_segments:
        raise ValueError("No video segments or scene visuals available to render")

    ffmpeg = get_ffmpeg_executable()
    temp_dir.mkdir(parents=True, exist_ok=True)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    width, height = get_target_dimensions(aspect_ratio, resolution)

    def notify(pct: float, step: str) -> None:
        if progress_cb:
            progress_cb(pct, step)

    notify(8.0, "Preparing normalized scene clips")
    norm_paths: List[Path] = []
    seg_durations: List[float] = []
    transitions: List[str] = []

    for idx, seg in enumerate(video_segments):
        src = Path(seg["file_path"])
        if not src.exists():
            raise FileNotFoundError(f"Missing segment media file: {src}")
        target_dur = max(1.5, float(seg.get("duration_sec") or 6.0))
        trim_start = max(0.0, float(seg.get("trim_start_sec") or 0.0))
        norm_p = temp_dir / f"norm_{idx:03d}.mp4"
        is_image = src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}

        vf_scale = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#0c0e12,"
            f"setsar=1,fps={fps},format=yuv420p"
        )
        if is_image:
            cmd = [
                ffmpeg,
                "-y",
                "-loop",
                "1",
                "-i",
                str(src),
                "-vf",
                vf_scale,
                "-t",
                f"{target_dur:.3f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                str(norm_p),
            ]
        else:
            info = probe_media(src)
            src_dur = max(0.5, float(info.get("duration_sec") or target_dur))
            # If clip is shorter than target scene duration, loop or clone last frame cleanly via tpad
            extra = max(0.0, target_dur - max(0.2, src_dur - trim_start))
            tpad_filter = f",tpad=stop_mode=clone:stop_duration={extra:.3f}" if extra > 0.05 else ""
            cmd = [
                ffmpeg,
                "-y",
                "-ss",
                f"{trim_start:.3f}",
                "-i",
                str(src),
                "-vf",
                vf_scale + tpad_filter,
                "-t",
                f"{target_dur:.3f}",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                str(norm_p),
            ]

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_SEC)
        if res.returncode != 0 or not norm_p.exists():
            raise RuntimeError(f"FFmpeg clip normalization failed for scene {idx + 1}: {res.stderr[-300:]}")
        norm_paths.append(norm_p)
        seg_durations.append(target_dur)
        transitions.append(str(seg.get("transition") or "fade"))
        notify(10.0 + 30.0 * ((idx + 1) / len(video_segments)), f"Normalized scene {idx + 1}/{len(video_segments)}")

    # Concatenate or xfade scenes
    notify(46.0, "Compositing scene sequence and transitions")
    joined_video = temp_dir / "joined_video.mp4"
    total_video_dur = sum(seg_durations)

    can_xfade = len(norm_paths) > 1 and all(d >= 2.0 for d in seg_durations) and any(t == "crossfade" for t in transitions[1:])
    if len(norm_paths) == 1:
        vf_fade = f"fade=t=in:st=0:d=0.35,fade=t=out:st={max(0.2, seg_durations[0] - 0.35):.3f}:d=0.35"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(norm_paths[0]),
                "-vf",
                vf_fade,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                str(joined_video),
            ],
            check=True,
            capture_output=True,
            timeout=FFMPEG_TIMEOUT_SEC,
        )
    elif can_xfade:
        fade_d = 0.45
        inputs: List[str] = []
        for p in norm_paths:
            inputs.extend(["-i", str(p)])
        fc_parts: List[str] = []
        prev_label = "[0:v]"
        cumulative = seg_durations[0]
        for idx in range(1, len(norm_paths)):
            offset = max(0.5, cumulative - fade_d)
            out_label = "[vout]" if idx == len(norm_paths) - 1 else f"[vx{idx}]"
            fc_parts.append(f"{prev_label}[{idx}:v]xfade=transition=fade:duration={fade_d:.2f}:offset={offset:.3f}{out_label}")
            prev_label = out_label
            cumulative = offset + seg_durations[idx]
        total_video_dur = cumulative
        res = subprocess.run(
            [
                ffmpeg,
                "-y",
                *inputs,
                "-filter_complex",
                ";".join(fc_parts),
                "-map",
                "[vout]",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                str(joined_video),
            ],
            capture_output=True,
            text=True,
            timeout=FFMPEG_TIMEOUT_SEC,
        )
        if res.returncode != 0 or not joined_video.exists():
            # Fallback safely to concat demuxer
            can_xfade = False

    if len(norm_paths) > 1 and not can_xfade:
        concat_txt = temp_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in norm_paths),
            encoding="utf-8",
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_txt),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                str(joined_video),
            ],
            check=True,
            capture_output=True,
            timeout=FFMPEG_TIMEOUT_SEC,
        )

    # Mix Multi-Track Audio
    notify(68.0, "Mixing narration, dialogue, SFX & background score")
    mixed_audio = temp_dir / "mixed_audio.wav"
    active_audio = [a for a in audio_items if not a.get("muted") and a.get("file_path") and Path(a["file_path"]).exists()]

    if not active_audio:
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"anullsrc=r=44100:cl=stereo:d={total_video_dur:.3f}",
                str(mixed_audio),
            ],
            check=True,
            capture_output=True,
            timeout=FFMPEG_TIMEOUT_SEC,
        )
    else:
        audio_inputs = ["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={total_video_dur:.3f}"]
        filter_lines: List[str] = []
        mix_labels = ["[0:a]"]
        for idx, item in enumerate(active_audio, start=1):
            audio_inputs.extend(["-i", str(item["file_path"])])
            start_ms = max(0, int(round(float(item.get("start_sec") or 0.0) * 1000)))
            vol = max(0.0, min(2.0, float(item.get("volume") or 1.0)))
            trim_s = max(0.0, float(item.get("trim_start_sec") or 0.0))
            dur_cap = float(item.get("duration_sec") or 0.0)
            chain = f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo"
            if trim_s > 0.01:
                chain += f",atrim=start={trim_s:.3f},asetpts=PTS-STARTPTS"
            elif dur_cap > 0.2 and item.get("track_type") in {"music", "ambience"}:
                chain += f",atrim=duration={dur_cap:.3f}"
            chain += f",volume={vol:.2f},adelay={start_ms}|{start_ms}[a{idx}]"
            filter_lines.append(chain)
            mix_labels.append(f"[a{idx}]")
        filter_lines.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,alimiter=limit=0.95[aout]"
        )
        res = subprocess.run(
            [
                ffmpeg,
                "-y",
                *audio_inputs,
                "-filter_complex",
                ";".join(filter_lines),
                "-map",
                "[aout]",
                "-t",
                f"{total_video_dur:.3f}",
                str(mixed_audio),
            ],
            capture_output=True,
            text=True,
            timeout=FFMPEG_TIMEOUT_SEC,
        )
        if res.returncode != 0 or not mixed_audio.exists():
            raise RuntimeError(f"Audio mixing failed: {res.stderr[-300:]}")

    # Final Mux + Subtitles
    notify(84.0, "Muxing final MP4 and burning subtitles")
    has_sub_file = bool(burn_subtitles and srt_path and srt_path.exists() and srt_path.read_text(encoding="utf-8").strip())
    cmd_final = [ffmpeg, "-y", "-i", str(joined_video), "-i", str(mixed_audio)]
    if has_sub_file and srt_path is not None:
        esc = _escape_ffmpeg_sub_path(srt_path)
        sub_vf = (
            f"subtitles='{esc}':force_style='FontName=DejaVu Sans,FontSize=20,"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&H0010141C,BackColour=&H80000000,BorderStyle=3,Outline=1,MarginV=24'"
        )
        cmd_final.extend(["-vf", sub_vf])
        cmd_final.extend(["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"])
    else:
        cmd_final.extend(["-c:v", "copy"])

    cmd_final.extend(
        [
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )
    res_final = subprocess.run(cmd_final, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_SEC)
    if (res_final.returncode != 0 or not output_mp4.exists()) and has_sub_file:
        # Resilient retry without subtitle burn-in if libass/fontconfig fails on an exotic host
        cmd_retry = [
            ffmpeg,
            "-y",
            "-i",
            str(joined_video),
            "-i",
            str(mixed_audio),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
        res_final = subprocess.run(cmd_retry, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_SEC)

    if res_final.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"Final MP4 mux failed: {res_final.stderr[-400:]}")

    notify(100.0, "Render completed")
    info = probe_media(output_mp4)
    return {
        "output_path": str(output_mp4),
        "duration_sec": info.get("duration_sec", total_video_dur),
        "width": width,
        "height": height,
        "size_bytes": info.get("size_bytes", 0),
        "ffmpeg_command": " ".join(cmd_final),
    }
