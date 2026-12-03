from __future__ import annotations

import base64
import binascii
from pathlib import Path
import re
import time

import httpx
import structlog

from services.core.hustler.api.routes.pipeline import _resolve_env_key

logger = structlog.get_logger()

_GEMINI_IMAGE_MODELS: tuple[str, ...] = ("gemini-3.1-flash-image-preview", "gemini-2.5-flash-image")
_NO_FLAG_RE = re.compile(r"(?:^|\s)--no\s+(.+?)(?=\s--[a-zA-Z0-9_-]+|\s*$)", re.IGNORECASE)
_MJ_FLAG_RE = re.compile(
    r"(?:^|\s)--(?:ar|v|style|s|q|chaos|stylize|seed|iw|stop|tile|weird|niji)\b(?:\s+\S+)?",
    re.IGNORECASE,
)


def _clean_visual_prompt(prompt: str) -> str:
    """Midjourney tarzı CLI bayraklarını doğal dil görsel istemine temizler."""
    raw = (prompt or "").strip()
    if not raw:
        raise ValueError("Görsel üretimi için geçerli bir AI promptu gerekir.")
    avoid_parts = [m.group(1).strip(" ,.") for m in _NO_FLAG_RE.finditer(raw) if m.group(1).strip(" ,.")]
    body = _NO_FLAG_RE.sub(" ", raw)
    body = _MJ_FLAG_RE.sub(" ", body)
    body = re.sub(r"\s--[a-zA-Z0-9_-]+\b", " ", body)
    body = re.sub(r"\s+", " ", body).strip(" ,.")
    if not body:
        raise ValueError("Prompt bayrakları temizlendikten sonra geçerli görsel tarifi kalmadı.")
    if avoid_parts:
        return f"{body}. Avoid: {', '.join(avoid_parts)}"
    return body


def _detect_image_ext(data: bytes) -> str:
    """Ham görsel baytlarının boyut ve magic-byte başlıklarını doğrular."""
    if not (100 <= len(data) <= 15 * 1024 * 1024):
        raise ValueError("Üretilen görsel boyutu geçerli aralık (100B–15MB) dışında.")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise ValueError("Desteklenmeyen veya bozuk görsel dosya başlığı (magic bytes).")


def _decode_inline_part(part: object) -> bytes | None:
    if not isinstance(part, dict):
        return None
    inline = part.get("inlineData") or part.get("inline_data")
    if not isinstance(inline, dict):
        return None
    b64_data = inline.get("data")
    if not isinstance(b64_data, str) or not b64_data.strip():
        return None
    try:
        return base64.b64decode(b64_data.strip(), validate=True)
    except (binascii.Error, ValueError):
        return None


def _extract_gemini_image_bytes(body: dict[str, object]) -> bytes | None:
    candidates = body.get("candidates")
    if not isinstance(candidates, list):
        return None
    for cand in candidates:
        if not isinstance(cand, dict):
            continue
        content = cand.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            continue
        for part in parts:
            decoded = _decode_inline_part(part)
            if decoded is not None:
                return decoded
    return None


async def _request_gemini_image(
    client: httpx.AsyncClient, api_key: str, model: str, clean_prompt: str
) -> bytes:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    payload: dict[str, object] = {
        "contents": [{"parts": [{"text": f"Vertical 9:16 composition. {clean_prompt}"}]}],
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"],
            "imageConfig": {"aspectRatio": "9:16"},
        },
    }
    resp = await client.post(url, headers=headers, json=payload)
    resp.raise_for_status()
    raw_json = resp.json()
    if not isinstance(raw_json, dict):
        raise ValueError(f"{model} geçersiz JSON döndürdü.")
    img_bytes = _extract_gemini_image_bytes(raw_json)
    if img_bytes is None:
        raise ValueError(f"{model} yanıtında görsel verisi bulunamadı.")
    return img_bytes


async def generate_slot_image_gemini(channel_id: str, slot_id: str, prompt: str) -> tuple[str, str]:
    """Mevcut GEMINI_API_KEY + httpx ile 9:16 görsel üretir; anahtar yoksa RuntimeError fırlatır."""
    api_key = _resolve_env_key("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY tanımlı değil.")
    clean_prompt = _clean_visual_prompt(prompt)

    async with httpx.AsyncClient(timeout=60.0) as client:
        last_exc: Exception | None = None
        for model in _GEMINI_IMAGE_MODELS:
            try:
                img_bytes = await _request_gemini_image(client, api_key, model, clean_prompt)
                ext = _detect_image_ext(img_bytes)
                safe_ch = re.sub(r"[^a-zA-Z0-9_-]", "_", channel_id) or "default"
                safe_slot = re.sub(r"[^a-zA-Z0-9_-]", "_", slot_id) or "slot"
                out_dir = Path("assets/channel_media") / safe_ch
                out_dir.mkdir(parents=True, exist_ok=True)
                dest = out_dir / f"ai_{safe_slot}_{int(time.time() * 1000)}.{ext}"
                dest.write_bytes(img_bytes)
                logger.info("slot_ai_image_generated", model=model, path=dest.as_posix(), bytes=len(img_bytes))
                return dest.as_posix(), model
            except httpx.HTTPError as exc:
                logger.warning("gemini_image_model_http_error", model=model, error=str(exc))
                last_exc = exc
            except ValueError as exc:
                if "bulunamadı" not in str(exc) and "geçersiz JSON" not in str(exc):
                    raise
                logger.warning("gemini_image_model_invalid_payload", model=model, error=str(exc))
                last_exc = exc
    raise RuntimeError(f"Gemini görsel üretimi başarısız: {last_exc}") from last_exc
