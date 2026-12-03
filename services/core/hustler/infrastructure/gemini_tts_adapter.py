from __future__ import annotations

import base64
from pathlib import Path
import re
import shutil
import wave

import httpx
import structlog

from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
from services.core.hustler.infrastructure.tts_port import TTSPort
from services.core.hustler.services.voice_mastering import (
    VOICE_STYLE_PRESETS,
    align_words_to_audio_envelope,
    master_voice_file,
    probe_audio_duration_sec,
    resolve_voice_preset,
)

logger = structlog.get_logger()

GEMINI_VOICES: list[dict[str, str]] = [
    {"voice_id": "gemini:Kore:shorts_energetic", "name": "Kore — Gemini Stüdyo TR (Enerjik Shorts)"},
    {"voice_id": "gemini:Charon:documentary_deep", "name": "Charon — Gemini Stüdyo TR (Derin Belgesel)"},
    {"voice_id": "gemini:Puck:news_fast", "name": "Puck — Gemini Stüdyo TR (Hızlı Analiz)"},
    {"voice_id": "gemini:Fenrir:documentary_deep", "name": "Fenrir — Gemini Stüdyo TR (Güçlü Erkek)"},
    {"voice_id": "gemini:Aoede:story_calm", "name": "Aoede — Gemini Stüdyo TR (Sıcak Hikâye)"},
]

_ALLOWED_GEMINI_VOICES: frozenset[str] = frozenset({"Kore", "Charon", "Puck", "Fenrir", "Aoede"})
_GEMINI_TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent"


def parse_gemini_voice(voice_id: str) -> tuple[str, str]:
    """gemini:<VoiceName>:<StylePreset> kimliğini beyaz listeyle doğrular."""
    parts = [p.strip() for p in (voice_id or "").split(":")]
    raw_name = parts[1] if len(parts) >= 2 and parts[0] == "gemini" else ""
    raw_style = parts[2] if len(parts) >= 3 and parts[0] == "gemini" else ""
    voice_name = raw_name if raw_name in _ALLOWED_GEMINI_VOICES else "Kore"
    style_key = raw_style if raw_style in VOICE_STYLE_PRESETS else "shorts_energetic"
    return voice_name, style_key


def _parse_pcm_sample_rate(mime_type: str) -> int:
    m = re.search(r"rate=(\d+)", mime_type or "", re.IGNORECASE)
    if not m:
        return 24000
    return max(8000, min(48000, int(m.group(1))))


def _extract_audio_inline(data: object) -> tuple[bytes, str]:
    cands = data.get("candidates") if isinstance(data, dict) else None
    parts: object = ((cands[0].get("content") or {}).get("parts") if isinstance(cands, list) and cands and isinstance(cands[0], dict) else None)
    if isinstance(parts, list):
        for part in parts:
            if not isinstance(part, dict):
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict) and inline.get("data"):
                raw_bytes = base64.b64decode(str(inline["data"]))
                if len(raw_bytes) < 64:
                    raise ValueError("Gemini TTS boş veya yetersiz ses baytı döndürdü")
                mime = str(inline.get("mimeType") or inline.get("mime_type") or "")
                return raw_bytes, mime
    raise ValueError("Gemini TTS yanıtında inlineData ses verisi bulunamadı")


def _write_raw_audio_tmp(raw_bytes: bytes, mime_type: str, out_file: Path) -> tuple[Path, int]:
    is_wav = raw_bytes.startswith(b"RIFF")
    is_mp3 = raw_bytes.startswith(b"ID3") or (len(raw_bytes) > 2 and raw_bytes[0] == 0xFF and (raw_bytes[1] & 0xE0) == 0xE0)
    rate = _parse_pcm_sample_rate(mime_type)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    if is_mp3:
        raw_tmp = out_file.with_name(f"{out_file.stem}.raw_tmp.mp3")
        raw_tmp.write_bytes(raw_bytes)
        return raw_tmp, rate
    raw_tmp = out_file.with_name(f"{out_file.stem}.raw_tmp.wav")
    if is_wav:
        raw_tmp.write_bytes(raw_bytes)
        return raw_tmp, rate
    pcm = raw_bytes[: len(raw_bytes) - (len(raw_bytes) % 2)]
    with wave.open(str(raw_tmp), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)
    return raw_tmp, rate


class GeminiTTSAdapter(TTSPort):
    """Gemini 2.5 Flash Native TTS adaptörü (24kHz PCM + Broadcast Voice Mastering)."""

    def __init__(self, api_key: str, timeout_sec: float = 60.0) -> None:
        self.api_key = api_key.strip()
        self.timeout_sec = max(10.0, float(timeout_sec))
        self.total_chars_processed = 0

    async def generate_audio_with_timing(
        self, text: str, output_path: str, voice_id: str
    ) -> list[WordTiming]:
        clean_text = text.strip() or "Hustler"
        voice_name, style_key = parse_gemini_voice(voice_id)
        preset = resolve_voice_preset(style_key)
        logger.info("Gemini Stüdyo TTS isteği", voice=voice_name, style=style_key, karakter=len(clean_text))

        payload = {
            "contents": [{"parts": [{"text": f"{preset.gemini_directive}\n\n{clean_text}"}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
            },
        }
        async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
            resp = await client.post(
                _GEMINI_TTS_URL,
                headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            raw_bytes, mime_type = _extract_audio_inline(resp.json())

        out_file = Path(output_path)
        raw_tmp, rate = _write_raw_audio_tmp(raw_bytes, mime_type, out_file)
        try:
            if not master_voice_file(raw_tmp, out_file, trim_silence=True):
                shutil.copyfile(raw_tmp, out_file)
        finally:
            if raw_tmp.exists():
                raw_tmp.unlink(missing_ok=True)

        self.total_chars_processed += len(clean_text)
        measured_dur = probe_audio_duration_sec(out_file)
        if measured_dur <= 0.1:
            measured_dur = max(1.0, len(raw_bytes) / float(max(1, 2 * rate)))
        logger.info("Gemini Stüdyo TTS başarılı", voice=voice_name, sure=measured_dur, dosya=out_file.as_posix())
        return align_words_to_audio_envelope(clean_text, out_file, measured_dur)

    async def generate_audio_stream(self, text: str, output_path: str, voice_id: str) -> None:
        await self.generate_audio_with_timing(text, output_path, voice_id)

    def get_total_chars_processed(self) -> int:
        return self.total_chars_processed
