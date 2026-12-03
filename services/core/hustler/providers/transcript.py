from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Optional

import httpx
import structlog
from youtube_transcript_api import TranscriptsDisabled, VideoUnavailable, YouTubeTranscriptApi

from services.core.hustler.infrastructure.win_proc import win_popen_kwargs

logger = structlog.get_logger()

_TRANSCRIPT_TAG_RE = re.compile(
    r"(?:\[[^\]]{1,32}\]|\(\s*(?:müzik|music|alkış|applause|gülme|laughter|sfx|sound)\s*\)|♪+)",
    re.IGNORECASE,
)


def _clean_transcript_text(raw: str) -> str:
    cleaned = _TRANSCRIPT_TAG_RE.sub(" ", raw or "")
    return re.sub(r"\s+", " ", cleaned).strip()


@dataclass(frozen=True)
class TranscriptSegment:
    text: str
    start_sec: float
    duration_sec: float


@dataclass
class TranscriptResult:
    video_id: str
    text: Optional[str] = None
    language_code: Optional[str] = None
    translation_required: bool = False
    requires_whisper: bool = False
    error_message: Optional[str] = None
    segments: list[TranscriptSegment] = field(default_factory=list)


def _extract_groq_segments(data: dict[str, object]) -> tuple[list[TranscriptSegment], str]:
    raw_segs = data.get("segments")
    segments: list[TranscriptSegment] = []
    if isinstance(raw_segs, list):
        for seg in raw_segs:
            if not isinstance(seg, dict):
                continue
            txt = _clean_transcript_text(str(seg.get("text") or ""))
            if not txt:
                continue
            start_val = max(0.0, round(float(str(seg.get("start") or 0.0)), 3))
            end_val = float(str(seg.get("end") or start_val))
            dur_val = max(0.2, round(end_val - start_val, 3))
            segments.append(TranscriptSegment(text=txt, start_sec=start_val, duration_sec=dur_val))
    raw_full = _clean_transcript_text(str(data.get("text") or ""))
    full_text = raw_full or " ".join(s.text for s in segments)
    return segments, full_text


def _extract_mono_mp3(video_path: str, out_mp3: Path) -> bool:
    for bitrate in ("32k", "16k"):
        cmd = [
            "ffmpeg", "-y", "-nostdin", "-i", video_path,
            "-vn", "-acodec", "libmp3lame", "-ac", "1", "-ar", "16000", "-b:a", bitrate,
            str(out_mp3),
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=30, check=False, **win_popen_kwargs())
        if proc.returncode == 0 and out_mp3.is_file() and 0 < out_mp3.stat().st_size <= 24 * 1024 * 1024:
            return True
    return out_mp3.is_file() and out_mp3.stat().st_size > 0


async def transcribe_audio_with_groq(video_path: str, target_language: str = "tr") -> TranscriptResult:
    """GROQ_API_KEY tanımlıysa geçici 16kHz mono MP3 üzerinden Groq Whisper STT çalıştırır."""
    from services.core.hustler.api.routes import pipeline as pipeline_routes

    vid = Path(video_path).stem or "local"
    api_key = pipeline_routes._resolve_env_key("GROQ_API_KEY")
    if not api_key or not Path(video_path).is_file() or not shutil.which("ffmpeg"):
        return TranscriptResult(video_id=vid, requires_whisper=True, error_message="GROQ_API_KEY or audio source unavailable")

    fd, tmp_name = tempfile.mkstemp(prefix="hustler_stt_", suffix=".mp3")
    os.close(fd)
    tmp_mp3 = Path(tmp_name)
    try:
        ok = await asyncio.to_thread(_extract_mono_mp3, video_path, tmp_mp3)
        if not ok:
            return TranscriptResult(video_id=vid, requires_whisper=True, error_message="Audio extraction failed")
        audio_bytes = tmp_mp3.read_bytes()
        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {api_key}"}
        form = {
            "model": "whisper-large-v3-turbo",
            "response_format": "verbose_json",
            "language": target_language or "tr",
            "timestamp_granularities[]": "segment",
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                url,
                headers=headers,
                data=form,
                files={"file": (tmp_mp3.name, audio_bytes, "audio/mpeg")},
            )
        if resp.status_code != 200:
            return TranscriptResult(video_id=vid, requires_whisper=True, error_message=f"Groq HTTP {resp.status_code}")
        payload = resp.json()
        if not isinstance(payload, dict):
            return TranscriptResult(video_id=vid, requires_whisper=True, error_message="Invalid Groq payload")
        segments, full_text = _extract_groq_segments(payload)
        if not full_text:
            return TranscriptResult(video_id=vid, requires_whisper=True, error_message="Empty Groq transcript")
        return TranscriptResult(
            video_id=vid,
            text=full_text,
            language_code=str(payload.get("language") or target_language or "tr"),
            translation_required=False,
            requires_whisper=False,
            segments=segments,
        )
    except Exception as exc:
        logger.warning("groq_whisper_stt_failed", video_id=vid, error=str(exc))
        return TranscriptResult(video_id=vid, requires_whisper=True, error_message=str(exc))
    finally:
        tmp_mp3.unlink(missing_ok=True)


class TranscriptProvider:
    """
    K-302: Priority Routing Destekli Altyazı Sağlayıcısı.
    Öncelik 1: YouTube Yerleşik Altyazısı (Hızlı & Ücretsiz)
    Öncelik 2: Whisper Devri (Groq Whisper STT)
    """

    def __init__(self, target_language: str = "en") -> None:
        self.target_language = target_language

    def _pick_transcript(self, transcript_list: object) -> object | None:
        if not hasattr(transcript_list, "__iter__"):
            return None
        fallback: object | None = None
        for raw_item in transcript_list:
            item: object = raw_item
            if not getattr(item, "is_generated", True):
                return item
            if fallback is None and getattr(item, "is_generated", False):
                fallback = item
        return fallback

    def _fetch_native_transcript_sync(self, video_id: str) -> TranscriptResult:
        try:
            api = YouTubeTranscriptApi()
            transcript_list = api.list(video_id)
            transcript = self._pick_transcript(transcript_list)
            if transcript is None:
                return TranscriptResult(video_id=video_id, requires_whisper=True, error_message="No transcripts found")

            lang_code = str(getattr(transcript, "language_code", self.target_language) or self.target_language)
            translation_required = not lang_code.startswith(self.target_language)
            fetch_fn = getattr(transcript, "fetch")
            transcript_data = fetch_fn()

            segments: list[TranscriptSegment] = []
            parts: list[str] = []
            for entry in transcript_data:
                txt = _clean_transcript_text(str(entry.get("text", "") if isinstance(entry, dict) else getattr(entry, "text", "")))
                if not txt:
                    continue
                raw_s = entry.get("start", 0.0) if isinstance(entry, dict) else getattr(entry, "start", 0.0)
                raw_d = entry.get("duration", 0.0) if isinstance(entry, dict) else getattr(entry, "duration", 0.0)
                segments.append(
                    TranscriptSegment(
                        text=txt,
                        start_sec=max(0.0, round(float(str(raw_s or 0.0)), 3)),
                        duration_sec=max(0.2, round(float(str(raw_d or 0.0)), 3)),
                    )
                )
                parts.append(txt)
            if not parts:
                return TranscriptResult(video_id=video_id, requires_whisper=True, error_message="Empty cleaned transcript")

            return TranscriptResult(
                video_id=video_id,
                text=" ".join(parts),
                language_code=lang_code,
                translation_required=translation_required,
                requires_whisper=False,
                segments=segments,
            )
        except (TranscriptsDisabled, VideoUnavailable) as e:
            return TranscriptResult(video_id=video_id, requires_whisper=True, error_message=type(e).__name__)
        except Exception as e:
            return TranscriptResult(video_id=video_id, requires_whisper=True, error_message=f"Unknown Error: {str(e)}")

    async def get_transcript(self, video_id: str) -> TranscriptResult:
        """Asenkron İstek Yönlendirici."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._fetch_native_transcript_sync, video_id)
