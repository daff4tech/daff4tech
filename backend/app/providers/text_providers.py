import hashlib
import json
import re
import time
from typing import Any, Dict, List, Optional

import httpx

from ..config import API_TIMEOUT_SEC, get_secret
from .base import ProviderDescriptor, ProviderTestResult, TextGenerationResult, TextProvider


def _extract_json_block(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return None


class OllamaTextProvider(TextProvider):
    descriptor = ProviderDescriptor(
        provider_id="ollama",
        category="text",
        display_name="Ollama (Local LLM)",
        tier=1,
        free_status="100% Free Local Self-Hosted",
        license="MIT (Ollama) / Model-specific (Apache-2.0 for Qwen/Mistral)",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="http://127.0.0.1:11434",
        models=["qwen3:8b", "llama3.2:3b", "gemma3:4b", "mistral:7b"],
        default_model="llama3.2:3b",
        capabilities=["story", "script", "character", "storyboard", "qc", "json_mode"],
        limitations="Requires local Ollama service running and model weights pulled (2–6 GB RAM/VRAM).",
        default_enabled=True,
        verification_status="Unverified",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{url}/api/tags")
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code} from {url}", latency_ms=ms)
                data = r.json()
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                if not models:
                    return ProviderTestResult(True, "online", "Ollama reachable, no models pulled yet (run: ollama pull llama3.2:3b)", [], ms)
                return ProviderTestResult(True, "online", f"Connected ({len(models)} local models)", models, ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"Ollama not reachable at {url}: {exc}")

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = "",
        base_url: str = "",
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 2000,
        context: Optional[Dict[str, Any]] = None,
    ) -> TextGenerationResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        chosen = model or self.descriptor.default_model
        payload: Dict[str, Any] = {
            "model": chosen,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if json_mode:
            payload["format"] = "json"
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SEC) as client:
            r = await client.post(f"{url}/api/chat", json=payload)
            r.raise_for_status()
            data = r.json()
        text = data.get("message", {}).get("content", "")
        tokens = int(data.get("eval_count", 0)) + int(data.get("prompt_eval_count", 0))
        return TextGenerationResult(
            text=text,
            provider_id=self.descriptor.provider_id,
            model_name=chosen,
            tokens_used=tokens,
            raw_json=_extract_json_block(text) if json_mode else None,
        )


class LlamaCppTextProvider(TextProvider):
    descriptor = ProviderDescriptor(
        provider_id="llama_cpp",
        category="text",
        display_name="llama.cpp Server (Local GGUF)",
        tier=1,
        free_status="100% Free Local Self-Hosted",
        license="MIT",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="http://127.0.0.1:8080",
        models=["local-gguf"],
        default_model="local-gguf",
        capabilities=["story", "script", "character", "storyboard", "qc", "openai_compat"],
        limitations="Requires llama-server running locally with a GGUF file loaded.",
        default_enabled=True,
        verification_status="Unverified",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{url}/v1/models")
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}", latency_ms=ms)
                data = r.json()
                models = [m.get("id", "local-gguf") for m in data.get("data", [])]
                return ProviderTestResult(True, "online", "llama.cpp server connected", models or ["local-gguf"], ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"llama.cpp not reachable at {url}: {exc}")

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = "",
        base_url: str = "",
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 2000,
        context: Optional[Dict[str, Any]] = None,
    ) -> TextGenerationResult:
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        chosen = model or self.descriptor.default_model
        payload: Dict[str, Any] = {
            "model": chosen,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SEC) as client:
            r = await client.post(f"{url}/v1/chat/completions", json=payload)
            r.raise_for_status()
            data = r.json()
        text = data["choices"][0]["message"]["content"]
        tokens = int(data.get("usage", {}).get("total_tokens", 0))
        return TextGenerationResult(
            text=text,
            provider_id=self.descriptor.provider_id,
            model_name=chosen,
            tokens_used=tokens,
            raw_json=_extract_json_block(text) if json_mode else None,
        )


class GeminiFreeTextProvider(TextProvider):
    descriptor = ProviderDescriptor(
        provider_id="gemini_free",
        category="text",
        display_name="Google Gemini API (Free Tier)",
        tier=2,
        free_status="Official Free Tier (No Credit Card)",
        license="Google API Terms (Proprietary Service)",
        requires_api_key=True,
        env_key_names=["GEMINI_API_KEY"],
        default_base_url="https://generativelanguage.googleapis.com/v1beta",
        models=["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3.5-flash"],
        default_model="gemini-2.5-flash",
        capabilities=["story", "script", "character", "storyboard", "qc", "json_mode"],
        limitations="5–15 RPM & daily RPD quota; free tier prompts may be used by Google to improve products outside EU/UK/EEA.",
        default_enabled=False,
        verification_status="Unverified",
    )

    def is_configured(self, base_url: str = "") -> bool:
        return bool(get_secret("GEMINI_API_KEY"))

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        key = get_secret("GEMINI_API_KEY")
        if not key:
            return ProviderTestResult(False, "missing_key", "GEMINI_API_KEY is not configured")
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(f"{url}/models?key={key}")
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}: {r.text[:160]}", latency_ms=ms)
                models = [m.get("name", "").replace("models/", "") for m in r.json().get("models", [])[:12]]
                return ProviderTestResult(True, "online", "Gemini Free Tier key verified", models or self.descriptor.models, ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"Network check failed: {exc}")

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = "",
        base_url: str = "",
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        context: Optional[Dict[str, Any]] = None,
    ) -> TextGenerationResult:
        key = get_secret("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY missing")
        chosen = model or self.descriptor.default_model
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        body: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SEC) as client:
            r = await client.post(f"{url}/models/{chosen}:generateContent?key={key}", json=body)
            r.raise_for_status()
            data = r.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        tokens = int(data.get("usageMetadata", {}).get("totalTokenCount", 0))
        return TextGenerationResult(
            text=text,
            provider_id=self.descriptor.provider_id,
            model_name=chosen,
            tokens_used=tokens,
            raw_json=_extract_json_block(text) if json_mode else None,
        )


class GroqFreeTextProvider(TextProvider):
    descriptor = ProviderDescriptor(
        provider_id="groq_free",
        category="text",
        display_name="GroqCloud (Free Plan)",
        tier=2,
        free_status="Official Free Developer Plan (No Card)",
        license="Proprietary Platform / Open Weights",
        requires_api_key=True,
        env_key_names=["GROQ_API_KEY"],
        default_base_url="https://api.groq.com/openai/v1",
        models=["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3-32b"],
        default_model="openai/gpt-oss-20b",
        capabilities=["story", "script", "character", "storyboard", "qc", "openai_compat"],
        limitations="30 RPM, 1,000 RPD, ~200K tokens/day cap on free plan (Llama removed from free plan in 2026).",
        default_enabled=False,
        verification_status="Unverified",
    )

    def is_configured(self, base_url: str = "") -> bool:
        return bool(get_secret("GROQ_API_KEY"))

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        key = get_secret("GROQ_API_KEY")
        if not key:
            return ProviderTestResult(False, "missing_key", "GROQ_API_KEY is not configured")
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(f"{url}/models", headers={"Authorization": f"Bearer {key}"})
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}: {r.text[:160]}", latency_ms=ms)
                models = [m.get("id", "") for m in r.json().get("data", []) if m.get("id")]
                return ProviderTestResult(True, "online", "Groq Free Plan verified", models or self.descriptor.models, ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"Network check failed: {exc}")

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = "",
        base_url: str = "",
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        context: Optional[Dict[str, Any]] = None,
    ) -> TextGenerationResult:
        key = get_secret("GROQ_API_KEY")
        if not key:
            raise RuntimeError("GROQ_API_KEY missing")
        chosen = model or self.descriptor.default_model
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        payload: Dict[str, Any] = {
            "model": chosen,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SEC) as client:
            r = await client.post(
                f"{url}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json=payload,
            )
            r.raise_for_status()
            data = r.json()
        text = data["choices"][0]["message"]["content"]
        tokens = int(data.get("usage", {}).get("total_tokens", 0))
        return TextGenerationResult(
            text=text,
            provider_id=self.descriptor.provider_id,
            model_name=chosen,
            tokens_used=tokens,
            raw_json=_extract_json_block(text) if json_mode else None,
        )


class OpenRouterFreeTextProvider(TextProvider):
    descriptor = ProviderDescriptor(
        provider_id="openrouter_free",
        category="text",
        display_name="OpenRouter (:free Models)",
        tier=2,
        free_status="Free Tier (20 RPM / 50 RPD without top-up)",
        license="Router Terms / Underlying Model Licenses",
        requires_api_key=True,
        env_key_names=["OPENROUTER_API_KEY"],
        default_base_url="https://openrouter.ai/api/v1",
        models=["openrouter/free"],
        default_model="openrouter/free",
        capabilities=["story", "script", "character", "storyboard", "qc"],
        limitations="50 requests/day without $10 account top-up; free roster rotates and faces congestion.",
        default_enabled=False,
        verification_status="Unverified",
    )

    def is_configured(self, base_url: str = "") -> bool:
        return bool(get_secret("OPENROUTER_API_KEY"))

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        key = get_secret("OPENROUTER_API_KEY")
        if not key:
            return ProviderTestResult(False, "missing_key", "OPENROUTER_API_KEY is not configured")
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(f"{url}/models", headers={"Authorization": f"Bearer {key}"})
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}", latency_ms=ms)
                free_models = [
                    m.get("id", "")
                    for m in r.json().get("data", [])
                    if str(m.get("id", "")).endswith(":free")
                ][:15]
                return ProviderTestResult(True, "online", "OpenRouter verified", free_models or ["openrouter/free"], ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"Network check failed: {exc}")

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = "",
        base_url: str = "",
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        context: Optional[Dict[str, Any]] = None,
    ) -> TextGenerationResult:
        key = get_secret("OPENROUTER_API_KEY")
        if not key:
            raise RuntimeError("OPENROUTER_API_KEY missing")
        chosen = model or self.descriptor.default_model
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        payload = {
            "model": chosen,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SEC) as client:
            r = await client.post(
                f"{url}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json=payload,
            )
            r.raise_for_status()
            data = r.json()
        text = data["choices"][0]["message"]["content"]
        tokens = int(data.get("usage", {}).get("total_tokens", 0))
        return TextGenerationResult(
            text=text,
            provider_id=self.descriptor.provider_id,
            model_name=chosen,
            tokens_used=tokens,
            raw_json=_extract_json_block(text) if json_mode else None,
        )


class CloudflareTextProvider(TextProvider):
    descriptor = ProviderDescriptor(
        provider_id="cloudflare_ai_text",
        category="text",
        display_name="Cloudflare Workers AI (Text)",
        tier=2,
        free_status="10,000 Neurons/day Free (Resets 00:00 UTC)",
        license="Cloudflare Terms / Open Weights",
        requires_api_key=True,
        env_key_names=["CF_API_TOKEN", "CF_ACCOUNT_ID"],
        default_base_url="https://api.cloudflare.com/client/v4",
        models=["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/qwen/qwen2.5-72b-instruct"],
        default_model="@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        capabilities=["story", "script", "character", "storyboard", "qc"],
        limitations="10,000 daily Neuron budget shared across text and image tasks.",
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
                    f"{url}/accounts/{account}/ai/models/search?per_page=5",
                    headers={"Authorization": f"Bearer {token}"},
                )
                ms = int((time.monotonic() - t0) * 1000)
                if r.status_code != 200:
                    return ProviderTestResult(False, "error", f"HTTP {r.status_code}", latency_ms=ms)
                return ProviderTestResult(True, "online", "Cloudflare Workers AI verified", self.descriptor.models, ms)
        except Exception as exc:
            return ProviderTestResult(False, "offline", f"Network check failed: {exc}")

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = "",
        base_url: str = "",
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        context: Optional[Dict[str, Any]] = None,
    ) -> TextGenerationResult:
        token = get_secret("CF_API_TOKEN")
        account = get_secret("CF_ACCOUNT_ID")
        if not token or not account:
            raise RuntimeError("CF_API_TOKEN / CF_ACCOUNT_ID missing")
        chosen = model or self.descriptor.default_model
        url = (base_url or self.descriptor.default_base_url).rstrip("/")
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SEC) as client:
            r = await client.post(
                f"{url}/accounts/{account}/ai/run/{chosen}",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
            )
            r.raise_for_status()
            data = r.json()
        text = data.get("result", {}).get("response", "")
        return TextGenerationResult(
            text=text,
            provider_id=self.descriptor.provider_id,
            model_name=chosen,
            raw_json=_extract_json_block(text) if json_mode else None,
        )


class LocalNarrativeEngineProvider(TextProvider):
    """
    Guaranteed $0 offline deterministic story, cinematography, character bible,
    and script breakdown planner. Always works with 0 RAM/GPU overhead and never
    pretends to be a neural LLM.
    """

    descriptor = ProviderDescriptor(
        provider_id="local_narrative_engine",
        category="text",
        display_name="Local Deterministic Narrative Engine (Built-In)",
        tier=1,
        free_status="100% Free Built-In Offline",
        license="MIT",
        requires_api_key=False,
        env_key_names=[],
        default_base_url="internal://narrative-engine",
        models=["deterministic-beat-planner-v1"],
        default_model="deterministic-beat-planner-v1",
        capabilities=["story", "script", "character", "storyboard", "qc", "offline"],
        limitations="Rule-based beat planner for $0 offline operation; swap to Ollama or Gemini/Groq for creative generative prose.",
        default_enabled=True,
        verification_status="Tested",
    )

    async def test_connection(self, base_url: str = "", selected_model: str = "") -> ProviderTestResult:
        return ProviderTestResult(
            ok=True,
            status="online",
            message="Built-in deterministic story & cinematography planner ready (0 GPU / offline)",
            models=["deterministic-beat-planner-v1"],
            latency_ms=1,
        )

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str = "",
        base_url: str = "",
        json_mode: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 2000,
        context: Optional[Dict[str, Any]] = None,
    ) -> TextGenerationResult:
        ctx = context or {}
        task = ctx.get("task", "generic")
        payload = self._build_structured_output(task, ctx)
        text = json.dumps(payload, indent=2, ensure_ascii=False)
        return TextGenerationResult(
            text=text,
            provider_id=self.descriptor.provider_id,
            model_name="deterministic-beat-planner-v1",
            tokens_used=0,
            is_fallback=True,
            raw_json=payload,
        )

    def _build_structured_output(self, task: str, ctx: Dict[str, Any]) -> Dict[str, Any]:
        idea = str(ctx.get("user_idea") or "A small lantern-maker discovers a lost star in a quiet mountain village").strip()
        title = str(ctx.get("title") or "Untitled Animation").strip()
        style = str(ctx.get("animation_style") or "2D Stylized Cinematic").strip()
        mood = str(ctx.get("mood") or "Adventurous & Warm").strip()
        audience = str(ctx.get("target_audience") or "All Ages").strip()
        duration = int(ctx.get("target_duration_sec") or 24)
        lang = str(ctx.get("language") or "en").lower()

        seed = int(hashlib.sha256(f"{title}:{idea}".encode("utf-8")).hexdigest()[:8], 16)
        protagonist_names = ["Alya", "Kael", "Sora", "Milo", "Nara", "Rian"]
        companion_names = ["Lumi", "Bram", "Pip", "Tala", "Orin", "Kiko"]
        lead = protagonist_names[seed % len(protagonist_names)]
        companion = companion_names[(seed // 7) % len(companion_names)]

        # Extract meaningful nouns/keywords for contextual setting
        words = [w.strip(".,!?;:\"'()").lower() for w in idea.split() if len(w) > 3]
        theme_kw = words[:4] if words else ["discovery", "courage", "light", "journey"]
        is_id = lang.startswith("id")

        if task == "creative_director":
            return {
                "creative_brief": {
                    "project_title": title,
                    "interpreted_premise": idea,
                    "target_audience": audience,
                    "recommended_style": style,
                    "mood_and_tone": mood,
                    "color_script": ["#0f172a", "#1e3a5f", "#f59e0b", "#38bdf8", "#fef3c7"],
                    "recommended_scene_count": max(3, min(6, round(duration / 6))),
                    "target_duration_sec": duration,
                    "pipeline_strategy": [
                        "Establish protagonist silhouette and clear color contrast against environment.",
                        "Use 3-to-4-beat visual arc: Hook -> Discovery -> Turning Point -> Resolution.",
                        "Synchronize narration pacing to ~2.3 words/second for clear animation timing.",
                    ],
                    "director_notes": f"Focus visual framing on {theme_kw[0]} motifs using {style} lighting.",
                }
            }

        if task == "story_writer":
            if is_id:
                logline = f"{lead} menembus batas dunia sunyi demi mengungkap misteri di balik '{idea[:70]}'."
                act1 = f"Di tengah suasana {mood.lower()}, {lead} menemukan pertanda ganjil yang mengubah hari biasanya."
                act2 = f"Bersama {companion}, {lead} menghadapi rintangan terbesar saat bayangan dan waktu kian menipis."
                act3 = f"Dengan keberanian dan empati, {lead} menuntaskan perjalanan dan membawa harapan baru."
                synopsis = f"{act1} {act2} {act3}"
                alt_title = f"Kronik {lead}: Cahaya Baru"
            else:
                logline = f"{lead} embarks on an atmospheric quest sparked by: {idea[:80]}."
                act1 = f"In a {mood.lower()} opening world, {lead} encounters an unexpected spark tied to {idea}."
                act2 = f"Joined by {companion}, {lead} crosses shifting terrain and confronts an escalating obstacle."
                act3 = f"Choosing ingenuity over fear, {lead} restores harmony and steps into a brighter horizon."
                synopsis = f"{act1} {act2} {act3}"
                alt_title = f"{title}: Parallel Cut"

            return {
                "title": title,
                "logline": logline,
                "synopsis": synopsis,
                "theme": f"Curiosity, resilience, and {theme_kw[0]}",
                "conflict": f"{lead} must overcome uncertainty before the moment fades forever.",
                "act_structure": {
                    "beginning": act1,
                    "middle": act2,
                    "ending": act3,
                },
                "outline": [
                    {"beat": "Opening Hook", "summary": act1},
                    {"beat": "Rising Discovery", "summary": f"{lead} and {companion} uncover the heart of the mystery."},
                    {"beat": "Climax & Choice", "summary": act2},
                    {"beat": "Warm Resolution", "summary": act3},
                ],
                "characters_summary": [
                    {"name": lead, "role": "Protagonist", "trait": "Curious, observant, determined"},
                    {"name": companion, "role": "Companion", "trait": "Resourceful, loyal, expressive"},
                ],
                "full_narration": f"{act1} {act2} {act3}",
                "alt_versions": [
                    {
                        "title": alt_title,
                        "angle": "Quiet visual poem with minimal dialogue and heightened ambient score.",
                        "synopsis": f"An introspective variation centered on {companion}'s perspective.",
                    }
                ],
            }

        if task == "character_designer":
            story_chars = ctx.get("story_characters") or [
                {"name": lead, "role": "Protagonist"},
                {"name": companion, "role": "Companion"},
            ]
            palettes = [
                ["#1e293b", "#38bdf8", "#f59e0b", "#f8fafc"],
                ["#312e81", "#fb7185", "#fde047", "#e2e8f0"],
                ["#14532d", "#34d399", "#fbbf24", "#ecfdf5"],
            ]
            designed = []
            for idx, ch in enumerate(story_chars[:4]):
                cname = ch.get("name") or (lead if idx == 0 else companion)
                crole = ch.get("role") or ("Protagonist" if idx == 0 else "Companion")
                pal = palettes[idx % len(palettes)]
                is_lead = idx == 0
                designed.append(
                    {
                        "name": cname,
                        "role": crole,
                        "age_desc": "Young adventurer" if is_lead else "Compact agile guide",
                        "appearance": f"Expressive eyes, clean {style} silhouette, balanced posture suited for {mood} lighting",
                        "clothing": "Layered travel cloak with glowing emblem and boots" if is_lead else "Utility satchel, scarf, and luminous badge",
                        "color_palette": pal,
                        "facial_features": "Warm determined eyes, sculpted brow, subtle rim highlights",
                        "proportions": "Stylized 1:5.5 heroic animation proportions" if is_lead else "Stylized 1:4 expressive companion proportions",
                        "personality": ch.get("trait") or ("Curious and brave" if is_lead else "Quick-witted and supportive"),
                        "voice_profile": {
                            "gender": "feminine" if idx % 2 == 0 else "masculine",
                            "tone": "Clear warm mid-range" if idx % 2 == 0 else "Grounded steady baritone",
                            "speed": 1.0,
                            "pitch": 54 if idx % 2 == 0 else 42,
                            "preferred_voice": "en+f3" if (idx % 2 == 0 and not is_id) else ("id" if is_id else "en+m3"),
                        },
                        "reference_prompt": (
                            f"Character turnaround sheet of {cname}, {crole}, {style}, "
                            f"wearing layered travel cloak, color palette {', '.join(pal)}, "
                            f"clean silhouette, neutral studio backdrop, animation bible quality"
                        ),
                    }
                )
            return {"characters": designed}

        if task == "script_breakdown":
            story = ctx.get("story") or {}
            acts = story.get("act_structure") or {}
            chars = ctx.get("characters") or [{"name": lead}, {"name": companion}]
            c1 = chars[0]["name"] if len(chars) > 0 else lead
            c2 = chars[1]["name"] if len(chars) > 1 else companion
            scene_count = max(3, min(5, round(duration / 6)))
            per_dur = round(max(4.5, duration / scene_count), 1)

            if is_id:
                templates = [
                    {
                        "title": "Fajar di Awal Kisah",
                        "location": "Lembah Berkabus",
                        "time_of_day": "Dawn",
                        "tone": "mysterious",
                        "narration": acts.get("beginning") or f"Di bawah langit fajar, {c1} menatap cakrawala yang mulai bersinar.",
                        "dialogue": [{"speaker": c1, "line": "Lihat itu... sesuatu memanggil kita dari balik kabut."}],
                        "visual": f"Wide establishing shot of {c1} standing on a ridge overlooking {idea[:55]} under golden-blue dawn light.",
                        "camera_angle": "Wide Establishing",
                        "camera_movement": "Slow Push In",
                        "motion_preset": "parallax_25d",
                        "sfx": "Soft morning wind and distant chime",
                    },
                    {
                        "title": "Penemuan Tak Terduga",
                        "location": "Hutan Lampion Kuno",
                        "time_of_day": "Day",
                        "tone": "warm",
                        "narration": f"Langkah demi langkah, {c1} dan {c2} menemukan jejak energi yang berdenyut lembut.",
                        "dialogue": [{"speaker": c2, "line": "Jangan terburu-buru, cahaya ini mengikuti detak langkah kita!"}],
                        "visual": f"Medium two-shot of {c1} and {c2} inspecting a glowing landmark surrounded by drifting light particles.",
                        "camera_angle": "Eye Level Medium",
                        "camera_movement": "Pan Left to Right",
                        "motion_preset": "pan_lr",
                        "sfx": "Footsteps on moss and gentle crystal resonance",
                    },
                    {
                        "title": "Ujian di Titik Balik",
                        "location": "Jembatan Awan Senja",
                        "time_of_day": "Sunset",
                        "tone": "tense",
                        "narration": acts.get("middle") or f"Saat senja memerah, badai kecil menguji tekad {c1} untuk terus melangkah.",
                        "dialogue": [{"speaker": c1, "line": "Kita sudah sejauh ini. Pegang tanganku, kita lewati bersama!"}],
                        "visual": f"Dramatic low-angle composition of {c1} bracing against amber sunset gusts with dynamic silhouettes.",
                        "camera_angle": "Low Angle Hero",
                        "camera_movement": "Ken Burns Zoom In",
                        "motion_preset": "ken_burns_in",
                        "sfx": "Rising wind gust and rhythmic pulse",
                    },
                    {
                        "title": "Cakrawala Baru",
                        "location": "Puncak Bintang",
                        "time_of_day": "Night",
                        "tone": "epic",
                        "narration": acts.get("ending") or f"Akhirnya cahaya pun menyatu dengan langit malam, membuka babak baru bagi {c1}.",
                        "dialogue": [{"speaker": c2, "line": "Kita berhasil! Dunia kembali terang."}],
                        "visual": f"Sweeping panoramic night finale with glowing stars reflecting over {c1} and {c2}.",
                        "camera_angle": "High Panoramic",
                        "camera_movement": "Zoom Out Reveal",
                        "motion_preset": "ken_burns_out",
                        "sfx": "Warm harmonic swell and shimmering bell",
                    },
                ]
            else:
                templates = [
                    {
                        "title": "The Quiet Threshold",
                        "location": "Misty Ridge Overlook",
                        "time_of_day": "Dawn",
                        "tone": "mysterious",
                        "narration": acts.get("beginning") or f"At first light, {c1} stands at the edge of a quiet world shaped by {idea[:55]}.",
                        "dialogue": [{"speaker": c1, "line": "Look toward the horizon... something is waking up."}],
                        "visual": f"Wide establishing shot of {c1} silhouetted against layered dawn mist and warm rim lighting, {style}.",
                        "camera_angle": "Wide Establishing",
                        "camera_movement": "Slow Push In",
                        "motion_preset": "parallax_25d",
                        "sfx": "Soft dawn breeze and distant resonant chime",
                    },
                    {
                        "title": "The Luminous Clue",
                        "location": "Ancient Lantern Grove",
                        "time_of_day": "Day",
                        "tone": "warm",
                        "narration": f"Together with {c2}, {c1} follows faint trails of light woven through the silent canopy.",
                        "dialogue": [{"speaker": c2, "line": "Stay close—the light answers whenever we move forward!"}],
                        "visual": f"Medium shot of {c1} and {c2} discovering a glowing core amidst stylized foliage and sunbeams, {style}.",
                        "camera_angle": "Eye Level Medium",
                        "camera_movement": "Pan Left to Right",
                        "motion_preset": "pan_lr",
                        "sfx": "Soft footsteps and crystalline shimmer",
                    },
                    {
                        "title": "Crossing the Storm",
                        "location": "Suspended Sky Bridge",
                        "time_of_day": "Sunset",
                        "tone": "tense",
                        "narration": acts.get("middle") or f"As twilight deepens, sudden gusts test {c1}'s resolve at the narrow crossing.",
                        "dialogue": [{"speaker": c1, "line": "Steady now! Hold on and we will make it across!"}],
                        "visual": f"Dynamic low-angle dramatic shot of {c1} pushing forward through amber sunset clouds, {style}.",
                        "camera_angle": "Low Angle Dramatic",
                        "camera_movement": "Ken Burns Zoom In",
                        "motion_preset": "ken_burns_in",
                        "sfx": "Swirling wind whoosh and deep percussive impact",
                    },
                    {
                        "title": "A Brighter Horizon",
                        "location": "Starlit Sanctuary",
                        "time_of_day": "Night",
                        "tone": "epic",
                        "narration": acts.get("ending") or f"Beneath an open sky of stars, {c1} watches harmony return to the valley below.",
                        "dialogue": [{"speaker": c2, "line": "We made it. Every lantern is shining again."}],
                        "visual": f"Grand wide pull-back of {c1} and {c2} under a radiant starry night sky, {style}.",
                        "camera_angle": "Wide Panoramic",
                        "camera_movement": "Zoom Out Reveal",
                        "motion_preset": "ken_burns_out",
                        "sfx": "Warm uplifting chord swell and gentle chime",
                    },
                ]

            # Add a 5th mid-journey scene if duration requested >= 28s
            if scene_count == 5:
                templates.insert(
                    2,
                    {
                        "title": "Hidden Mechanism" if not is_id else "Gerbang Rahasia",
                        "location": "Ruang Gema Kuno" if is_id else "Echoing Stone Chamber",
                        "time_of_day": "Cyberpunk" if "sci" in idea.lower() or "cyber" in idea.lower() else "Sunset",
                        "tone": "playful",
                        "narration": (
                            f"Di dalam ruang batu tua, {c2} menemukan cara membuka kunci waktu."
                            if is_id
                            else f"Inside a vaulted alcove, {c2} spots the hidden pattern that unlocks the next path."
                        ),
                        "dialogue": [{"speaker": c2, "line": "Aha! Right there!" if not is_id else "Ketemu! Ini kuncinya!"}],
                        "visual": f"Three-quarter composition of {c2} activating glowing geometric runes in {style}.",
                        "camera_angle": "Three-Quarter Shot",
                        "camera_movement": "Pan Right to Left",
                        "motion_preset": "pan_rl",
                        "sfx": "Mechanical click and warm synth tone",
                    },
                )

            selected = templates[:scene_count]
            scenes_out = []
            for idx, item in enumerate(selected):
                sc_num = idx + 1
                sc_code = f"SC-{sc_num:02d}"
                scenes_out.append(
                    {
                        "scene_code": sc_code,
                        "title": item["title"],
                        "location": item["location"],
                        "time_of_day": item["time_of_day"],
                        "characters_present": [c1, c2] if sc_num > 1 else [c1],
                        "narration": item["narration"],
                        "dialogue": item["dialogue"],
                        "emotional_tone": item["tone"],
                        "visual_description": item["visual"],
                        "duration_sec": per_dur,
                        "transition": "fade" if idx == 0 else "crossfade",
                        "audio_requirements": {
                            "ambience": item["sfx"],
                            "sfx": item["sfx"],
                            "music_mood": item["tone"],
                        },
                        "shots": [
                            {
                                "shot_code": f"{sc_code}-SH-01",
                                "camera_angle": item["camera_angle"],
                                "camera_movement": item["camera_movement"],
                                "composition": "Rule of Thirds with clear foreground depth",
                                "subject": c1 if sc_num % 2 == 1 else f"{c1} & {c2}",
                                "action": item["narration"],
                                "environment": f"{item['location']} ({item['time_of_day']})",
                                "duration_sec": per_dur,
                                "image_prompt": f"{item['visual']} Cinematic {style}, {mood} lighting, rich atmosphere.",
                                "animation_prompt": f"{item['camera_movement']} camera motion, gentle atmospheric drift, expressive silhouette motion.",
                                "motion_preset": item["motion_preset"],
                                "sound_requirements": item["sfx"],
                            }
                        ],
                    }
                )
            return {"scenes": scenes_out}

        if task == "storyboard_artist":
            scenes = ctx.get("scenes") or []
            boards = []
            for idx, sc in enumerate(scenes):
                boards.append(
                    {
                        "scene_code": sc.get("scene_code"),
                        "framing": f"Shot {idx + 1}: {sc.get('title')} — clear foreground/midground/sky separation",
                        "continuity_note": f"Maintain {sc.get('time_of_day')} palette and character scale consistency.",
                        "storyboard_prompt": f"Clean animation storyboard panel, {sc.get('visual_description')}, framing guides, tonal shading.",
                    }
                )
            return {"storyboard_notes": boards}

        return {"status": "ok", "note": "Deterministic planner response"}
