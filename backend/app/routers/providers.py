from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException

from ..providers.registry import provider_registry
from ..providers.speech_providers import KokoroOnnxSpeechProvider
from ..schemas.studio import ProviderConfigUpdate
from ..services.hardware import detect_hardware_profile

router = APIRouter(prefix="/api", tags=["providers"])


@router.get("/hardware")
def get_hardware() -> Dict[str, Any]:
    return detect_hardware_profile()


@router.get("/providers")
def list_providers(category: Optional[str] = None) -> Dict[str, Any]:
    return {"providers": provider_registry.list_providers(category)}


@router.get("/providers/voices")
def list_speech_voices() -> Dict[str, Any]:
    voices_by_provider = {}
    for cfg in provider_registry.list_providers("speech"):
        inst = provider_registry.get_instance(cfg["provider_id"])
        if inst and hasattr(inst, "list_voices"):
            voices_by_provider[cfg["provider_id"]] = inst.list_voices()  # type: ignore[attr-defined]
    return {"voices": voices_by_provider}


@router.patch("/providers/{provider_id}")
def update_provider(provider_id: str, body: ProviderConfigUpdate) -> Dict[str, Any]:
    try:
        updated = provider_registry.update_provider_config(
            provider_id=provider_id,
            enabled=body.enabled,
            base_url=body.base_url,
            selected_model=body.selected_model,
            api_key=body.api_key,
            extra_secret=body.extra_secret,
            config=body.config,
        )
        return {"provider": updated}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/providers/{provider_id}/test")
async def test_provider(provider_id: str) -> Dict[str, Any]:
    try:
        return await provider_registry.test_provider(provider_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/providers/kokoro/download")
async def download_kokoro_weights() -> Dict[str, Any]:
    inst = provider_registry.get_instance("kokoro_onnx")
    if not isinstance(inst, KokoroOnnxSpeechProvider):
        raise HTTPException(status_code=404, detail="Kokoro provider not registered")
    try:
        paths = await inst.download_weights()
        test_res = await provider_registry.test_provider("kokoro_onnx")
        return {"ok": True, "paths": paths, "test": test_res}
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not download Kokoro-82M ONNX files from GitHub Releases: {exc}",
        )
