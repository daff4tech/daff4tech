import time
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..agents.base import record_asset
from ..config import ALLOWED_UPLOAD_EXTENSIONS, MAX_UPLOAD_BYTES, safe_project_dir, safe_resolve_under
from ..db.database import db_session, new_id, rows_to_list
from ..providers.registry import provider_registry
from ..services.media import probe_media

router = APIRouter(tags=["assets"])


class VoicePreviewRequest(BaseModel):
    text: str
    voice_id: str = "en+f3"
    provider_id: Optional[str] = None
    language: str = "en"
    speed: float = 1.0
    pitch: int = 50


class AudioGenRequest(BaseModel):
    prompt: str
    kind: str = "sfx"  # sfx | ambience | music
    mood: str = "warm"
    duration_sec: float = 4.0
    provider_id: Optional[str] = None


@router.get("/api/projects/{project_id}/assets")
def list_assets(project_id: str, asset_type: Optional[str] = None) -> Dict[str, Any]:
    with db_session() as conn:
        if asset_type:
            rows = rows_to_list(
                conn.execute(
                    "SELECT * FROM assets WHERE project_id = ? AND asset_type = ? ORDER BY created_at DESC",
                    (project_id, asset_type),
                ).fetchall()
            )
        else:
            rows = rows_to_list(
                conn.execute("SELECT * FROM assets WHERE project_id = ? ORDER BY created_at DESC", (project_id,)).fetchall()
            )
    return {"assets": rows}


@router.post("/api/projects/{project_id}/assets/upload")
async def upload_asset(
    project_id: str,
    asset_type: str = Form("image"),
    scene_id: Optional[str] = Form(None),
    file: UploadFile = File(...),
) -> Dict[str, Any]:
    proj_dir = safe_project_dir(project_id)
    orig_name = Path(file.filename or "upload.bin").name
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'")

    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 25 MB limit")

    safe_name = f"up_{new_id()}{ext}"
    dest = safe_resolve_under(proj_dir / "assets", proj_dir / "assets" / safe_name)
    dest.write_bytes(raw)
    info = probe_media(dest)
    ast_id = record_asset(
        project_id=project_id,
        asset_type=asset_type,
        filename=safe_name,
        file_path=str(dest),
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=len(raw),
        source_provider="user_upload",
        source_model="manual",
        license_name="User Supplied",
        scene_id=scene_id,
        duration_sec=info.get("duration_sec"),
        width=info.get("width"),
        height=info.get("height"),
    )
    return {"ok": True, "asset_id": ast_id, "url_path": f"/media/{project_id}/{safe_name}"}


@router.get("/media/{project_id}/{filename:path}")
def serve_project_media(project_id: str, filename: str) -> FileResponse:
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=403, detail="Forbidden path")
    try:
        proj_dir = safe_project_dir(project_id)
        target = safe_resolve_under(proj_dir / "assets", proj_dir / "assets" / filename)
    except ValueError:
        raise HTTPException(status_code=403, detail="Forbidden path")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Media file not found")
    return FileResponse(path=str(target), filename=target.name)


@router.post("/api/projects/{project_id}/voice/preview")
async def preview_voice(project_id: str, body: VoicePreviewRequest) -> Dict[str, Any]:
    proj_dir = safe_project_dir(project_id)
    candidates = provider_registry.ordered_candidates("speech", "local_low_resource", body.provider_id)
    out_p = proj_dir / "assets" / f"voice_preview_{int(time.time())}.wav"
    last_err = None
    for pid in candidates:
        inst = provider_registry.get_instance(pid)
        cfg = provider_registry.get_provider_config(pid)
        if not inst or not cfg or not cfg.get("enabled"):
            continue
        try:
            res = await inst.synthesize(  # type: ignore[attr-defined]
                text=body.text,
                output_path=out_p,
                voice_id=body.voice_id,
                language=body.language,
                speed=body.speed,
                pitch=body.pitch,
            )
            ast_id = record_asset(
                project_id=project_id,
                asset_type="voice",
                filename=res.file_path.name,
                file_path=str(res.file_path),
                mime_type="audio/wav",
                size_bytes=res.file_path.stat().st_size,
                source_provider=res.provider_id,
                source_model=res.model_name,
                prompt=body.text,
                license_name=res.license_name,
                duration_sec=res.duration_sec,
                metadata={"voice_id": res.voice_id, "preview": True},
            )
            return {
                "ok": True,
                "asset_id": ast_id,
                "url_path": f"/media/{project_id}/{res.file_path.name}",
                "duration_sec": res.duration_sec,
                "provider_id": res.provider_id,
                "voice_id": res.voice_id,
            }
        except Exception as exc:
            last_err = str(exc)
            continue
    raise HTTPException(status_code=500, detail=f"Voice synthesis failed: {last_err}")


@router.post("/api/projects/{project_id}/audio/generate")
async def generate_audio_clip(project_id: str, body: AudioGenRequest) -> Dict[str, Any]:
    proj_dir = safe_project_dir(project_id)
    candidates = provider_registry.ordered_candidates("audio", "local_low_resource", body.provider_id)
    out_p = proj_dir / "assets" / f"aud_{body.kind}_{int(time.time())}.wav"
    last_err = None
    for pid in candidates:
        inst = provider_registry.get_instance(pid)
        cfg = provider_registry.get_provider_config(pid)
        if not inst or not cfg or not cfg.get("enabled"):
            continue
        if cfg.get("requires_api_key") and not cfg.get("has_api_key"):
            continue
        try:
            res = await inst.generate_audio(  # type: ignore[attr-defined]
                prompt=body.prompt,
                output_path=out_p,
                kind=body.kind,
                mood=body.mood,
                duration_sec=body.duration_sec,
            )
            ast_id = record_asset(
                project_id=project_id,
                asset_type="music" if body.kind == "music" else "sfx",
                filename=res.file_path.name,
                file_path=str(res.file_path),
                mime_type="audio/wav" if res.file_path.suffix == ".wav" else "audio/mpeg",
                size_bytes=res.file_path.stat().st_size,
                source_provider=res.provider_id,
                source_model=res.model_name,
                prompt=body.prompt,
                license_name=res.license_name,
                source_url=res.source_url,
                duration_sec=res.duration_sec,
                metadata={"attribution": res.attribution},
            )
            return {
                "ok": True,
                "asset_id": ast_id,
                "url_path": f"/media/{project_id}/{res.file_path.name}",
                "duration_sec": res.duration_sec,
                "license": res.license_name,
                "provider_id": res.provider_id,
            }
        except Exception as exc:
            last_err = str(exc)
            continue
    raise HTTPException(status_code=500, detail=f"Audio generation failed: {last_err}")
