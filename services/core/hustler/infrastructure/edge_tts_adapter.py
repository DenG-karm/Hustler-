from __future__ import annotations

import asyncio
from pathlib import Path

import aiofiles
import edge_tts
import structlog

from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
from services.core.hustler.infrastructure.tts_port import TTSPort
from services.core.hustler.services.voice_mastering import VOICE_STYLE_PRESETS, master_voice_file

logger = structlog.get_logger()

EDGE_VOICES: list[dict[str, str]] = [
    {"voice_id": "edge:tr-TR-EmelNeural@shorts_energetic", "name": "Emel — Edge Pro TR (Enerjik Shorts)"},
    {"voice_id": "edge:tr-TR-AhmetNeural@documentary_deep", "name": "Ahmet — Edge Pro TR (Derin Belgesel)"},
    {"voice_id": "edge:tr-TR-EmelNeural", "name": "Emel — Ücretsiz Neural TR (Akıcı)"},
    {"voice_id": "edge:tr-TR-AhmetNeural", "name": "Ahmet — Ücretsiz Neural TR (Derin)"},
    {"voice_id": "edge:en-US-AriaNeural", "name": "Aria — Ücretsiz Neural EN"},
    {"voice_id": "edge:en-US-AndrewNeural", "name": "Andrew — Ücretsiz Neural EN"},
]

_ELEVENLABS_TO_EDGE: dict[str, str] = {
    "pNInz6obpgDQGcFmaJgB": "tr-TR-AhmetNeural",
    "ErXwobaYiN019PkySvjV": "tr-TR-AhmetNeural",
    "21m00Tcm4TlvDq8ikWAM": "tr-TR-EmelNeural",
    "EXAVITQu4vr4xnSDxMaL": "tr-TR-EmelNeural",
}


def resolve_edge_voice(voice_id: str) -> str:
    """Kanal ses kimliğini Microsoft Edge Neural ses adına çevirir."""
    raw = (voice_id or "").strip().split("@", 1)[0].strip()
    if raw.startswith("edge:"):
        short = raw[5:].strip()
        return short or "tr-TR-EmelNeural"
    if raw in _ELEVENLABS_TO_EDGE:
        return _ELEVENLABS_TO_EDGE[raw]
    if raw.endswith("Neural") and "-" in raw:
        return raw
    return "tr-TR-EmelNeural"


def resolve_edge_voice_and_style(voice_id: str) -> tuple[str, str, str, str]:
    """(edge_voice, style_key, rate, pitch) döndürür."""
    raw = (voice_id or "").strip()
    base, style = raw.split("@", 1) if raw.startswith("edge:") and "@" in raw else (raw, "")
    edge_voice = resolve_edge_voice(base)
    preset = VOICE_STYLE_PRESETS.get(style.strip())
    if preset is not None:
        return edge_voice, preset.key, preset.edge_rate, preset.edge_pitch
    return edge_voice, "default", "+12%", "+0Hz"


def _boundary_to_timing(raw_offset: object, raw_duration: object, raw_text: object) -> WordTiming | None:
    word = str(raw_text or "").strip()
    if not word:
        return None
    try:
        off_ticks = int(round(float(str(raw_offset or 0))))
        dur_ticks = max(0, int(round(float(str(raw_duration or 0)))))
    except (TypeError, ValueError):
        return None
    start_ms = max(0, off_ticks // 10_000)
    end_ms = max(start_ms + 40, (off_ticks + dur_ticks) // 10_000)
    return WordTiming(word=word, start_ms=start_ms, end_ms=end_ms)


async def _collect_edge_stream(text: str, edge_voice: str, rate: str, pitch: str) -> tuple[bytes, list[WordTiming]]:
    communicate = edge_tts.Communicate(text, edge_voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    audio_parts = bytearray()
    timings: list[WordTiming] = []
    async for chunk in communicate.stream():
        if not isinstance(chunk, dict):
            continue
        kind = str(chunk.get("type") or "")
        if kind == "audio":
            data = chunk.get("data")
            if isinstance(data, (bytes, bytearray)) and data:
                audio_parts.extend(data)
        elif kind == "WordBoundary":
            wt = _boundary_to_timing(chunk.get("offset"), chunk.get("duration"), chunk.get("text"))
            if wt is not None:
                timings.append(wt)
    return bytes(audio_parts), timings


class EdgeTTSAdapter(TTSPort):
    """Microsoft Edge Neural TTS Pro adaptörü (WordBoundary + Broadcast Mastering)."""

    def __init__(self, timeout_sec: float = 45.0) -> None:
        self.timeout_sec = max(5.0, float(timeout_sec))
        self.total_chars_processed = 0

    async def generate_audio_with_timing(
        self, text: str, output_path: str, voice_id: str
    ) -> list[WordTiming]:
        clean_text = text.strip() or "Hustler"
        edge_voice, style_key, rate, pitch = resolve_edge_voice_and_style(voice_id)
        logger.info("Edge TTS isteği başlıyor", voice=edge_voice, style=style_key, rate=rate, karakter=len(clean_text))
        audio_bytes, timings = await asyncio.wait_for(
            _collect_edge_stream(clean_text, edge_voice, rate, pitch),
            timeout=self.timeout_sec,
        )
        if not audio_bytes:
            raise ValueError("Edge TTS boş ses akışı döndürdü")
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        async with aiofiles.open(out_file, "wb") as f:
            await f.write(audio_bytes)
        master_voice_file(out_file, out_file, trim_silence=False)
        self.total_chars_processed += len(clean_text)
        logger.info("Edge TTS başarılı", voice=edge_voice, kelime=len(timings), bayt=len(audio_bytes))
        return timings

    async def generate_audio_stream(self, text: str, output_path: str, voice_id: str) -> None:
        await self.generate_audio_with_timing(text, output_path, voice_id)

    def get_total_chars_processed(self) -> int:
        return self.total_chars_processed
