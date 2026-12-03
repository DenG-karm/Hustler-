from __future__ import annotations

import asyncio
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import httpx
import structlog

from services.core.hustler.infrastructure.win_proc import win_popen_kwargs
from services.core.hustler.providers.transcript import (
    TranscriptSegment,
    _clean_transcript_text,
    transcribe_audio_with_groq,
)

logger = structlog.get_logger()

_GEMINI_STT_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"


def _to_float(val: object, default: float = 0.0) -> float:
    try:
        if isinstance(val, (int, float, str)) and not isinstance(val, bool):
            return float(val)
    except (TypeError, ValueError):
        pass
    return default


def parse_gemini_transcript_json(raw_text: str) -> tuple[str, list[TranscriptSegment]]:
    """Gemini ses analizinden dönen JSON segment dizisini temiz TranscriptSegment listesine çevirir."""
    m = re.search(r"\[.*\]", raw_text, re.DOTALL)
    if not m:
        return "", []
    try:
        parsed = json.loads(m.group(0))
    except Exception:
        return "", []
    if not isinstance(parsed, list):
        return "", []
    segments: list[TranscriptSegment] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        txt = _clean_transcript_text(str(item.get("text") or ""))
        if not txt:
            continue
        st = max(0.0, round(_to_float(item.get("start_sec"), 0.0), 3))
        en = max(st + 0.2, round(_to_float(item.get("end_sec"), st + 1.5), 3))
        segments.append(TranscriptSegment(text=txt, start_sec=st, duration_sec=round(en - st, 3)))
    full = " ".join(s.text for s in segments).strip()
    return full, segments


def _extract_light_mp3(video_path: str, out_mp3: Path) -> bool:
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-i", video_path,
        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", "-t", "60", str(out_mp3),
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=30, check=False, **win_popen_kwargs())
    return proc.returncode == 0 and out_mp3.is_file() and 0 < out_mp3.stat().st_size <= 15 * 1024 * 1024


def _extract_candidate_text(data: object) -> str:
    if not isinstance(data, dict):
        return ""
    cands = data.get("candidates")
    if not isinstance(cands, list) or not cands or not isinstance(cands[0], dict):
        return ""
    content = cands[0].get("content")
    if not isinstance(content, dict):
        return ""
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts or not isinstance(parts[0], dict):
        return ""
    return str(parts[0].get("text") or "")


async def _transcribe_with_gemini(
    video_path: str, target_language: str, api_key: str
) -> tuple[str, list[TranscriptSegment]]:
    fd, tmp_name = tempfile.mkstemp(prefix="hustler_gm_stt_", suffix=".mp3")
    os.close(fd)
    tmp_mp3 = Path(tmp_name)
    try:
        ok = await asyncio.to_thread(_extract_light_mp3, video_path, tmp_mp3)
        if not ok:
            return "", []
        b64 = base64.b64encode(tmp_mp3.read_bytes()).decode("ascii")
        prompt = (
            f"Transcribe spoken speech in this audio ({target_language}) as short 1-4 word breath-faithful phrases with 0.05s precision. "
            "Exclude silent breath gaps between phrases. Return valid JSON array ONLY: "
            '[{"start_sec": 0.05, "end_sec": 0.85, "text": "..."}]. '
            "No markdown fences, no commentary, no [music] tags. Return [] if no speech."
        )
        payload = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "audio/mp3", "data": b64}}]}]}
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(_GEMINI_STT_URL, headers={"x-goog-api-key": api_key}, json=payload)
        if resp.status_code != 200:
            return "", []
        raw_txt = _extract_candidate_text(resp.json())
        return parse_gemini_transcript_json(raw_txt)
    except Exception as exc:
        logger.warning("gemini_video_transcribe_fallback", error=str(exc))
        return "", []
    finally:
        tmp_mp3.unlink(missing_ok=True)


async def extract_video_transcript(
    video_path: str, target_language: str = "tr"
) -> tuple[str, list[TranscriptSegment]]:
    """Yerel videodan Gemini Flash (ses MP3 inline_data) veya Groq Whisper yedeğiyle zaman damgalı transkript çıkarır."""
    from services.core.hustler.api.routes.pipeline import _resolve_env_key

    if not video_path or not Path(video_path).is_file():
        return "", []
    gemini_key = _resolve_env_key("GEMINI_API_KEY")
    if gemini_key and shutil.which("ffmpeg"):
        txt, segs = await _transcribe_with_gemini(video_path, target_language, gemini_key)
        if txt:
            return txt, segs
    stt = await transcribe_audio_with_groq(video_path, target_language=target_language)
    if stt.text and stt.text.strip():
        return stt.text.strip(), stt.segments
    return "", []
