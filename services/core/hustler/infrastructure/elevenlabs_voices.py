"""Canlı ElevenLabs ses kütüphanesi ve ses parametre sözleşmesi."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import time
from typing import Annotated

import httpx
from pydantic import Field
from pydantic.dataclasses import dataclass as pydantic_dataclass

ELEVENLABS_MODELS: tuple[str, ...] = (
    "eleven_multilingual_v2",
    "eleven_flash_v2_5",
    "eleven_turbo_v2_5",
    "eleven_v3",
)

FALLBACK_ELEVENLABS_VOICES: list[dict[str, str]] = [
    {"voice_id": "nPczCjzI2devNBz1zQrb", "name": "Brian — Derin & Sinematik Anlatıcı", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "onwK4e9ZLuTAKqWW03F9", "name": "Daniel — Otoriter & Belgesel", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "JBFqnCBsd6RMkjVDRZzb", "name": "George — Karizmatik Hikâye Anlatıcı", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "N2lVS1w4EtoT3dr4eOWO", "name": "Callum — Gerilimli & Gizemli", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "cjVigY5qzO86Huf0OWal", "name": "Eric — Akıcı & Modern Yayıncı", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "TX3LPaxmHKxFdv7VOQHJ", "name": "Liam — Enerjik Genç Shorts", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "CwhRBWXzGAHq8TQ4Fs17", "name": "Roger — Tok & Özgüvenli", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "pqHfZKP75CvOlQylNhV4", "name": "Bill — Belgesel & Tarih/Analiz", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "IKne3meq5aSn9XLyUdCD", "name": "Charlie — Enerjik & Dinamik", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "SAz9YHcvj6GT2YYXdXww", "name": "River — Doğal & Modern Hikâye", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "EXAVITQu4vr4xnSDxMaL", "name": "Sarah — Akıcı & Modern Kadın", "category": "premade", "provider": "elevenlabs"},
    {"voice_id": "pNInz6obpgDQGcFmaJgB", "name": "Adam — Klasik Derin Belgesel", "category": "premade", "provider": "elevenlabs"},
]

_CLONED_CATEGORIES = frozenset({"cloned", "generated", "professional"})
_VOICES_TTL_SEC = 300.0
_VOICES_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}


def _clamp_float(val: float, lo: float, hi: float) -> float:
    return round(max(lo, min(hi, float(val))), 2)


@dataclass(frozen=True)
class ElevenLabsVoiceSettings:
    model_id: str = "eleven_multilingual_v2"
    stability: float = 0.38
    similarity_boost: float = 0.80
    style: float = 0.45
    speed: float = 1.05
    use_speaker_boost: bool = True

    def clamped(self) -> ElevenLabsVoiceSettings:
        mid = self.model_id.strip() if self.model_id.strip() in ELEVENLABS_MODELS else "eleven_multilingual_v2"
        return ElevenLabsVoiceSettings(
            model_id=mid,
            stability=_clamp_float(self.stability, 0.0, 1.0),
            similarity_boost=_clamp_float(self.similarity_boost, 0.0, 1.0),
            style=_clamp_float(self.style, 0.0, 1.0),
            speed=_clamp_float(self.speed, 0.7, 1.2),
            use_speaker_boost=bool(self.use_speaker_boost),
        )

    def to_api_dict(self) -> dict[str, float | bool]:
        c = self.clamped()
        return {"stability": c.stability, "similarity_boost": c.similarity_boost, "style": c.style, "speed": c.speed, "use_speaker_boost": c.use_speaker_boost}

    def settings_cache_key(self) -> str:
        c = self.clamped()
        return f"{c.model_id}:{c.stability:.2f}:{c.similarity_boost:.2f}:{c.style:.2f}:{c.speed:.2f}:{int(c.use_speaker_boost)}"


@pydantic_dataclass
class ElevenLabsVoiceSettingsPayload:
    model_id: str = "eleven_multilingual_v2"
    stability: Annotated[float, Field(ge=0.0, le=1.0)] = 0.38
    similarity_boost: Annotated[float, Field(ge=0.0, le=1.0)] = 0.80
    style: Annotated[float, Field(ge=0.0, le=1.0)] = 0.45
    speed: Annotated[float, Field(ge=0.7, le=1.2)] = 1.05
    use_speaker_boost: bool = True

    def to_settings(self) -> ElevenLabsVoiceSettings:
        return ElevenLabsVoiceSettings(self.model_id, self.stability, self.similarity_boost, self.style, self.speed, self.use_speaker_boost).clamped()


def _float_field(src: dict[object, object], key: str, default: float) -> float:
    raw = src.get(key, default)
    return float(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else default


def voice_settings_cache_suffix(payload: object) -> str:
    if isinstance(payload, ElevenLabsVoiceSettingsPayload):
        return payload.to_settings().settings_cache_key()
    if isinstance(payload, ElevenLabsVoiceSettings):
        return payload.clamped().settings_cache_key()
    if isinstance(payload, dict) and payload:
        return ElevenLabsVoiceSettings(
            model_id=str(payload.get("model_id") or "eleven_multilingual_v2"),
            stability=_float_field(payload, "stability", 0.38),
            similarity_boost=_float_field(payload, "similarity_boost", 0.80),
            style=_float_field(payload, "style", 0.45),
            speed=_float_field(payload, "speed", 1.05),
            use_speaker_boost=bool(payload.get("use_speaker_boost", True)),
        ).clamped().settings_cache_key()
    return ""


def _parse_elevenlabs_voices(raw_voices: object) -> list[dict[str, str]]:
    if not isinstance(raw_voices, list):
        return []
    cloned: list[dict[str, str]] = []
    other: list[dict[str, str]] = []
    for item in raw_voices:
        if not isinstance(item, dict):
            continue
        vid = str(item.get("voice_id") or "").strip()
        name = str(item.get("name") or "").strip()
        if not vid or not name:
            continue
        cat = str(item.get("category") or "premade").strip().lower()
        is_custom = cat in _CLONED_CATEGORIES
        label = f"{name} — Klonlu (ElevenLabs)" if is_custom else f"{name} — ElevenLabs"
        entry = {"voice_id": vid, "name": label, "category": cat, "provider": "elevenlabs"}
        (cloned if is_custom else other).append(entry)
    return cloned + other


async def fetch_elevenlabs_voices(api_key: str, force_refresh: bool = False) -> list[dict[str, str]]:
    """ElevenLabs hesabındaki canlı/klonlu sesleri çeker; anahtar yoksa yedek listeyi döner."""
    clean_key = api_key.strip()
    if not clean_key:
        return [dict(v) for v in FALLBACK_ELEVENLABS_VOICES]
    cache_id = hashlib.sha256(clean_key.encode("utf-8")).hexdigest()[:16]
    now = time.monotonic()
    cached = _VOICES_CACHE.get(cache_id)
    if not force_refresh and cached is not None and (now - cached[0]) < _VOICES_TTL_SEC:
        return [dict(v) for v in cached[1]]

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": clean_key})
        if resp.status_code != 200:
            return [dict(v) for v in FALLBACK_ELEVENLABS_VOICES]
        parsed = _parse_elevenlabs_voices((resp.json() or {}).get("voices"))
        if not parsed:
            return [dict(v) for v in FALLBACK_ELEVENLABS_VOICES]
        _VOICES_CACHE[cache_id] = (now, parsed)
        return [dict(v) for v in parsed]
    except Exception:
        return [dict(v) for v in FALLBACK_ELEVENLABS_VOICES]
