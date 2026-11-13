from __future__ import annotations

import asyncio
import base64
import contextlib
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.pipeline import (
    AudioRequest,
    StudioSubtitleStyle,
    _get_cpu_budget,
    _handle_render_cancellation,
    _resolve_active_encoder,
    _resolve_chat_llm,
    _resolve_env_key,
    _write_valid_mp4_stub,
    generate_audio,
)
from services.core.hustler.db import Database
from services.core.hustler.domain.models.profile import RenderProfile
from services.core.hustler.generators.timeline_compiler import (
    MIN_CLIP_SEC,
    AudioMixSpec,
    SlotClip,
    TimelineCompiler,
    has_audio_stream,
)
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.infrastructure.youtube_downloader import YouTubeDownloader
from services.core.hustler.providers.transcript import TranscriptProvider
from services.core.hustler.render.ffmpeg_runner import (
    FFmpegRunner,
    RenderFailed,
    RenderProgress,
    RenderStalled,
    RenderTimeout,
)
from services.core.hustler.services.channel_profile import (
    ChannelProfile,
    build_channel_nle_presets,
    build_channel_profile,
)
from services.core.hustler.services.channel_stats import fetch_channel_live_stats
from services.core.hustler.storage.channels import Channel, ChannelRepository, ChannelTemplate
from services.core.hustler.storage.jobs import (
    TERMINAL_STATUSES,
    JobRepository,
    JobStateError,
    JobStatus,
)

import structlog

logger = structlog.get_logger()

router = APIRouter(dependencies=[Depends(verify_token)])


def _default_metrics() -> dict[str, int | float]:
    return {"total_scripts": 0, "total_research": 0, "avg_viral_score": 0.0}


@dataclass
class ChannelCreateRequest:
    name: Annotated[str, Field(min_length=2, description="Kanal adı (en az 2 karakter)")]
    channel_url: Annotated[str, Field(min_length=1, description="Kanal URL adresi")]
    description: str = ""


@dataclass
class ChannelResponse:
    id: str
    name: str
    channel_url: str
    description: str
    created_at: float
    metrics: dict[str, int | float] = field(default_factory=_default_metrics)


_VALID_LAYOUTS: frozenset[str] = frozenset({"fullscreen", "split_vertical", "center_overlay"})


@dataclass
class TemplateSlotPayload:
    slot_id: str
    label: str
    media_type: str = "image"
    media_path: str = ""
    start_sec: float = 0.0
    end_sec: float = 5.0
    layout: str = "fullscreen"
    media_type_b: str = "image"
    media_path_b: str = ""
    prompt: str = ""
    directive: str = ""
    subtitle: str = ""
    fitMode: Optional[str] = "cover"
    transition: Optional[str] = "crossfade"
    motionEffect: Optional[str] = "zoom_in"
    keepTemplateAudio: Optional[bool] = True


@dataclass
class TemplateCreateRequest:
    title: Annotated[str, Field(min_length=1)]
    base_video_path: Annotated[str, Field(min_length=1)]
    duration_sec: float = 15.0
    slots: list[TemplateSlotPayload] = field(default_factory=list)
    narration_script: str = ""
    voice_id: str = "21m00Tcm4TlvDq8ikWAM"


@dataclass
class TemplateUpdateRequest:
    title: Optional[str] = None
    duration_sec: Optional[float] = None
    slots: Optional[list[TemplateSlotPayload]] = None
    narration_script: Optional[str] = None
    subtitle_cues: Optional[list[dict[str, object]]] = None
    voice_id: Optional[str] = None
    transition: Optional[str] = None
    motionEffect: Optional[str] = None
    keepTemplateAudio: Optional[bool] = None
    subtitle: Optional[str] = None
    fitMode: Optional[str] = None


@dataclass
class TemplateAnalyzeRequest:
    topic: str = ""
    tone: str = "energetic"
    slot_count: Optional[int] = None


@dataclass
class TemplateTtsRequest:
    narration_script: Optional[str] = None
    voice_id: Optional[str] = None
    profile: str = "DRAFT"
    mode: Literal["blueprint", "broll"] = "blueprint"
    subtitle_style: Optional[StudioSubtitleStyle] = None
    original_audio: bool = True
    auto_ducking: bool = True
    template_volume: Annotated[int, Field(ge=0, le=100)] = 80
    voice_volume: Annotated[int, Field(ge=0, le=100)] = 100


@dataclass
class TemplateTtsOnlyRequest:
    narration_script: Optional[str] = None
    voice_id: Optional[str] = None
    subtitle_style: Optional[StudioSubtitleStyle] = None


@dataclass
class MediaUploadRequest:
    filename: str
    content_base64: str = ""
    source_path: str = ""


@dataclass
class TemplateFromUrlRequest:
    url: Annotated[str, Field(min_length=5)]
    title: str = ""
    duration_sec: float = 18.0


@dataclass
class ChannelProfileOverrideRequest:
    niche_label: Optional[str] = None
    content_style: Optional[str] = None
    audience: Optional[str] = None
    tone: Optional[str] = None
    niche_keywords: Optional[list[str]] = None
    visual_subject_en: Optional[str] = None


@dataclass
class SlotRegenerateRequest:
    slot_index: int = 0
    topic: str = ""
    instruction: str = ""


@dataclass
class SystemConfigUpdateRequest:
    gemini_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    elevenlabs_api_key: Optional[str] = None


def _mask_key(val: str) -> str:
    clean = val.strip()
    if not clean:
        return ""
    return f"{clean[:4]}...{clean[-4:]}" if len(clean) >= 8 else "****"


def _resolve_persist_env_path() -> Path:
    raw = os.environ.get("HUSTLER_DATA_DIR", "").strip()
    if raw:
        return Path(raw).resolve() / ".env"
    return Path(__file__).resolve().parents[5] / ".env"


def _build_system_config() -> dict[str, object]:
    gemini_key = _resolve_env_key("GEMINI_API_KEY")
    groq_key = _resolve_env_key("GROQ_API_KEY")
    eleven_key = _resolve_env_key("ELEVENLABS_API_KEY")
    engine = "gemini" if gemini_key else ("groq" if groq_key else "local_deterministic")
    ffmpeg_ok = bool(shutil.which("ffmpeg"))
    ffprobe_ok = bool(shutil.which("ffprobe"))
    ytdlp_ok = bool(shutil.which("yt-dlp"))
    raw_data_dir = os.environ.get("HUSTLER_DATA_DIR", "").strip()
    data_dir_path = Path(raw_data_dir).resolve() if raw_data_dir else Path.cwd().resolve()
    return {
        "gemini_configured": bool(gemini_key),
        "gemini_masked": _mask_key(gemini_key),
        "groq_configured": bool(groq_key),
        "groq_masked": _mask_key(groq_key),
        "elevenlabs_configured": bool(eleven_key),
        "elevenlabs_masked": _mask_key(eleven_key),
        "active_llm_engine": engine,
        "ffmpeg_available": ffmpeg_ok,
        "ffprobe_available": ffprobe_ok,
        "ytdlp_available": ytdlp_ok,
        "ffmpeg_ready": ffmpeg_ok,
        "ffprobe_ready": ffprobe_ok,
        "ytdlp_ready": ytdlp_ok,
        "data_dir": data_dir_path.as_posix(),
    }


def _persist_env_updates(updates: dict[str, str]) -> None:
    for k, v in updates.items():
        os.environ[k] = v
    env_path = _resolve_persist_env_path()
    existing = env_path.read_text(encoding="utf-8", errors="ignore").splitlines() if env_path.is_file() else []
    kept = [ln for ln in existing if not any(ln.strip().startswith(f"{k}=") for k in updates)]
    for k, v in updates.items():
        kept.append(f"{k}={v}")
    try:
        env_path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    except Exception:
        pass


def _repo(request: Request) -> ChannelRepository:
    repo = getattr(request.app.state, "channel_repo", None)
    if isinstance(repo, ChannelRepository):
        return repo
    db = getattr(request.app.state, "db", None)
    if not isinstance(db, Database):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Veritabanı başlatılmamış (DB not initialized in app.state)",
        )
    return ChannelRepository(db)


def _to_response(
    channel: Channel, metrics: dict[str, int | float]
) -> ChannelResponse:
    """Kanalı ve hesaplanmış gerçek metriklerini ChannelResponse nesnesine dönüştürür."""
    merged = _default_metrics()
    merged.update(metrics)
    return ChannelResponse(
        id=channel.id,
        name=channel.name,
        channel_url=channel.channel_url,
        description=channel.description,
        created_at=channel.created_at,
        metrics=merged,
    )


@router.get("/channels/system-config")
async def get_system_config(request: Request) -> dict[str, object]:
    _ = _repo(request)
    return _build_system_config()


@router.post("/channels/system-config")
async def update_system_config(
    payload: SystemConfigUpdateRequest, request: Request
) -> dict[str, object]:
    _ = _repo(request)
    updates: dict[str, str] = {}
    if payload.gemini_api_key is not None:
        updates["GEMINI_API_KEY"] = payload.gemini_api_key.strip()
    if payload.groq_api_key is not None:
        updates["GROQ_API_KEY"] = payload.groq_api_key.strip()
    if payload.elevenlabs_api_key is not None:
        updates["ELEVENLABS_API_KEY"] = payload.elevenlabs_api_key.strip()
    if updates:
        _persist_env_updates(updates)
    request.app.state.chat_llm_port = None
    request.app.state.tts_port = None
    return _build_system_config()


@router.get("/channels", response_model=list[ChannelResponse])
async def list_channels(request: Request) -> list[ChannelResponse]:
    """Tüm kayıtlı kanalları ve özet metriklerini listeler."""
    repo = _repo(request)
    pairs = await repo.list_all_with_metrics()
    return [_to_response(channel, metrics) for channel, metrics in pairs]


@router.post(
    "/channels",
    response_model=ChannelResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_channel(
    payload: ChannelCreateRequest, request: Request
) -> ChannelResponse:
    """Yeni bir kanal kaydı oluşturur."""
    repo = _repo(request)
    channel = await repo.create(
        name=payload.name.strip(),
        channel_url=payload.channel_url.strip(),
        description=payload.description.strip(),
    )
    metrics = await repo.get_metrics(channel.id)
    return _to_response(channel, metrics)


@router.get("/channels/{channel_id}", response_model=ChannelResponse)
async def get_channel_detail(
    channel_id: str, request: Request
) -> ChannelResponse:
    """Kanal detayını ve analiz özetini getirir."""
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Kanal bulunamadı: {channel_id}",
        )
    metrics = await repo.get_metrics(channel.id)
    return _to_response(channel, metrics)


@router.delete("/channels/{channel_id}")
async def delete_channel(
    channel_id: str, request: Request
) -> dict[str, str]:
    """Belirtilen kanalı siler."""
    deleted = await _repo(request).delete(channel_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Silinecek kanal bulunamadı: {channel_id}",
        )
    return {"status": "deleted", "channel_id": channel_id}


@router.get("/channels/{channel_id}/live-stats")
async def get_channel_live_stats(
    channel_id: str, request: Request, refresh: bool = False
) -> dict[str, object]:
    """Kanalın gerçek YouTube abone, video, Shorts, niş kıyaslamaları ve canlı istatistiklerini getirir."""
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Kanal bulunamadı: {channel_id}",
        )
    live_data = await fetch_channel_live_stats(channel.channel_url, force_refresh=refresh)
    raw_bench = live_data.get("niche_benchmarks")
    niche_q = str(live_data.get("niche_query") or channel.name)
    if isinstance(raw_bench, list) and raw_bench:
        bench_items = [it for it in raw_bench if isinstance(it, dict)]
        if bench_items:
            try:
                await repo.record_research(channel.id, niche_q, bench_items)
            except Exception:
                pass
    sqlite_metrics = await repo.get_metrics(channel.id)

    return {
        "channel_id": channel.id,
        "channel_name": channel.name,
        "channel_url": channel.channel_url,
        "description": channel.description,
        "ai_summary": getattr(channel, "ai_summary", ""),
        "created_at": channel.created_at,
        "live_data": live_data,
        "sqlite_metrics": sqlite_metrics,
    }


async def _get_or_build_channel_profile(
    repo: ChannelRepository,
    channel: Channel,
    request: Request,
    force_refresh: bool = False,
) -> ChannelProfile:
    if not force_refresh and channel.profile_json:
        try:
            data = json.loads(channel.profile_json)
            if isinstance(data, dict):
                return ChannelProfile.from_dict(data)
        except Exception:
            pass

    live_stats: Optional[dict[str, object]] = None
    try:
        live_stats = await fetch_channel_live_stats(channel.channel_url)
    except Exception as e:
        logger.warning("live_stats_fetch_failed_for_profile", error=str(e), channel_id=channel.id)

    llm = _resolve_chat_llm(request)
    profile = await build_channel_profile(channel, live_stats=live_stats, llm=llm)
    await repo.save_profile(channel.id, json.dumps(profile.to_dict(), ensure_ascii=False))
    return profile


@router.get("/channels/{channel_id}/profile")
async def get_channel_profile_endpoint(channel_id: str, request: Request) -> dict[str, object]:
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    profile = await _get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    return profile.to_dict()


@router.post("/channels/{channel_id}/profile/refresh")
async def refresh_channel_profile_endpoint(channel_id: str, request: Request) -> dict[str, object]:
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    profile = await _get_or_build_channel_profile(repo, channel, request, force_refresh=True)
    return profile.to_dict()


@router.post("/channels/{channel_id}/profile")
async def override_channel_profile_endpoint(
    channel_id: str, payload: ChannelProfileOverrideRequest, request: Request
) -> dict[str, object]:
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    current = await _get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    cur_dict = current.to_dict()
    if payload.niche_label is not None and payload.niche_label.strip():
        cur_dict["niche_label"] = payload.niche_label.strip()
    if payload.content_style is not None and payload.content_style.strip():
        cur_dict["content_style"] = payload.content_style.strip()
    if payload.audience is not None and payload.audience.strip():
        cur_dict["audience"] = payload.audience.strip()
    if payload.tone is not None and payload.tone.strip():
        cur_dict["tone"] = payload.tone.strip()
    if payload.niche_keywords is not None:
        cur_dict["niche_keywords"] = [str(k).strip() for k in payload.niche_keywords if str(k).strip()]
    if payload.visual_subject_en is not None and payload.visual_subject_en.strip():
        cur_dict["visual_subject_en"] = payload.visual_subject_en.strip()
    cur_dict["source"] = "user_override"
    cur_dict["confidence"] = 1.0

    updated_profile = ChannelProfile.from_dict(cur_dict)
    await repo.save_profile(channel.id, json.dumps(updated_profile.to_dict(), ensure_ascii=False))
    return updated_profile.to_dict()


ELEVENLABS_VOICES: list[dict[str, str]] = [
    {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel — Dinamik & Net (Reels/Shorts)"},
    {"voice_id": "pNInz6obpgDQGcFmaJgB", "name": "Adam — Derin & Belgesel Tonu"},
    {"voice_id": "EXAVITQu4vr4xnSDxMaL", "name": "Bella — Akıcı & Hikaye Anlatıcı"},
    {"voice_id": "ErXwobaYiN019PkySvjV", "name": "Antoni — Enerjik & Hızlı Kurgu"},
]


def _resolve_video_file(base_video_path: str) -> Optional[Path]:
    raw = base_video_path.strip()
    if not raw:
        return None
    name = Path(raw).name
    media_root = Path("assets/channel_media")
    extra = list(media_root.glob(f"*/{name}")) if media_root.is_dir() else []
    for candidate in (Path(raw), Path("assets/video") / name, *extra):
        if candidate.is_file() and candidate.stat().st_size > 256:
            return candidate
    return None


def _probe_media_meta(video_file: Path, fallback_duration: float) -> tuple[float, bool]:
    dur = max(6.0, fallback_duration)
    if not shutil.which("ffprobe"):
        return round(dur, 1), True
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(video_file)],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
        data = json.loads(proc.stdout or "{}")
        fmt_dur = float(str(data.get("format", {}).get("duration", 0.0) or 0.0))
        if fmt_dur > 1.0:
            dur = round(fmt_dur, 1)
        streams = data.get("streams")
        has_audio = any(isinstance(s, dict) and s.get("codec_type") == "audio" for s in streams) if isinstance(streams, list) else True
        return dur, has_audio
    except Exception:
        return round(dur, 1), True


def _detect_scene_cuts(video_file: Path, duration: float) -> list[float]:
    if not shutil.which("ffmpeg"):
        return []
    try:
        proc = subprocess.run(
            ["ffmpeg", "-nostdin", "-i", str(video_file), "-vf", "select='gt(scene,0.22)',showinfo", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        raw_times = [round(float(m), 1) for m in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr or "")]
        cuts: list[float] = []
        for t in sorted(set(raw_times)):
            if 0.6 <= t <= duration - 0.6 and (not cuts or t - cuts[-1] >= 0.7):
                cuts.append(t)
        return cuts[:15]
    except Exception:
        return []


def _build_slot_item(idx: int, total: int, start_t: float, end_t: float) -> dict[str, object]:
    seg = round(max(0.5, end_t - start_t), 1)
    transition = "zoom" if idx == 0 else ("whip" if seg < 1.8 else ("crossfade" if idx % 2 == 1 else "cut"))
    motion = ("zoom_in", "zoom_out", "pulse", "zoom_in")[idx % 4]
    role = "Kanca / Giriş" if idx == 0 else ("Kapanış & Vurgu" if idx == total - 1 else f"Gelişme Sahnesi {idx}")
    return {
        "slot_id": f"slot_{idx + 1}",
        "label": f"#{idx + 1} {role}",
        "media_type": "video" if idx % 2 == 1 else "image",
        "media_path": "",
        "start_sec": round(start_t, 1),
        "end_sec": round(end_t, 1),
        "layout": "fullscreen",
        "transition": transition,
        "motionEffect": motion,
        "keepTemplateAudio": True,
        "fitMode": "cover",
        "directive": f"9:16 dikey kurgu ({seg}s), {transition} geçişi ve {motion} kamera hareketi.",
        "prompt": "Cinematic vertical 9:16 shot, dramatic volumetric lighting, 8k photorealistic --ar 9:16 --v 6.0",
        "subtitle": "",
    }


def _deconstruct_template_video(
    base_video_path: str, fallback_duration: float = 15.0
) -> tuple[float, list[dict[str, object]], bool]:
    dur = max(6.0, fallback_duration)
    has_audio = True
    cuts: list[float] = []
    vfile = _resolve_video_file(base_video_path)
    if vfile is not None:
        dur, has_audio = _probe_media_meta(vfile, dur)
        cuts = _detect_scene_cuts(vfile, dur)
    if not cuts:
        s1 = round(min(3.0, dur * 0.25), 1)
        s2 = round(min(dur - 2.0, dur * 0.75), 1)
        cuts = [s1, s2]
    points = [0.0, *cuts, round(dur, 1)]
    total = len(points) - 1
    slots = [_build_slot_item(i, total, points[i], points[i + 1]) for i in range(total)]
    return round(dur, 1), slots, has_audio


def _default_template_slots(duration_sec: float) -> list[dict[str, object]]:
    return _deconstruct_template_video("", duration_sec)[1]


def _build_template_cues(narration: str, duration_sec: float) -> list[dict[str, object]]:
    sentences = [s.strip() for s in narration.replace("\n", " ").split(".") if s.strip()]
    if not sentences:
        sentences = [narration.strip() or "Kanca ve ana kurgu metni."]
    step = round(max(2.0, duration_sec / len(sentences)), 1)
    cues: list[dict[str, object]] = []
    cursor = 0.0
    for idx, sent in enumerate(sentences):
        end_t = round(min(duration_sec, cursor + step), 1) if idx < len(sentences) - 1 else round(duration_sec, 1)
        cues.append({
            "index": idx + 1,
            "start_sec": round(cursor, 1),
            "end_sec": max(round(cursor + 0.5, 1), end_t),
            "text": f"{sent}.",
        })
        cursor = end_t
    return cues


def _p_slot(
    idx: int,
    label: str,
    start_t: float,
    end_t: float,
    layout: str,
    transition: str,
    motion: str,
    directive: str,
    subtitle: str = "",
    prompt: str = "",
) -> dict[str, object]:
    return {
        "slot_id": f"slot_{idx}",
        "label": f"#{idx} {label}",
        "media_type": "video" if idx % 2 == 0 else "image",
        "media_path": "",
        "start_sec": start_t,
        "end_sec": end_t,
        "layout": layout,
        "transition": transition,
        "motionEffect": motion,
        "keepTemplateAudio": True,
        "fitMode": "cover",
        "directive": directive,
        "prompt": prompt or "Cinematic vertical 9:16 shot, dramatic volumetric lighting, 8k photorealistic --ar 9:16 --v 6.0",
        "subtitle": subtitle,
    }


_ALLOWED_MEDIA_EXTS: set[str] = {
    ".mp4", ".mov", ".webm", ".mkv", ".avi",
    ".mp3", ".wav", ".m4a",
    ".png", ".jpg", ".jpeg", ".webp",
}


def _validate_filename_ext(filename: str) -> None:
    fn = filename.strip()
    if fn and Path(fn).suffix.lower() not in _ALLOWED_MEDIA_EXTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Desteklenmeyen dosya uzantısı",
        )


def _validate_source_path(source_path: str) -> Path | None:
    raw = source_path.strip()
    if not raw:
        return None
    p = Path(raw)
    if (
        ".." in p.parts
        or p.is_symlink()
        or not p.is_file()
        or p.suffix.lower() not in _ALLOWED_MEDIA_EXTS
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Geçersiz veya güvensiz kaynak dosya yolu",
        )
    return p


def _validate_media_upload(filename: str, source_path: str) -> Path | None:
    _validate_filename_ext(filename)
    return _validate_source_path(source_path)


@router.post("/channels/{channel_id}/media-upload")
async def upload_channel_media(
    channel_id: str, payload: MediaUploadRequest, request: Request
) -> dict[str, object]:
    _ = _repo(request)
    src = _validate_media_upload(payload.filename, payload.source_path)
    safe_ch = re.sub(r"[^a-zA-Z0-9._-]", "_", channel_id) or "default"
    media_dir = Path("assets/channel_media") / safe_ch
    media_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(payload.filename or "media.mp4").name) or "media.mp4"
    dest = media_dir / safe_name
    if src is not None:
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
    elif payload.content_base64.strip():
        raw_b64 = payload.content_base64.strip().split(",")[-1]
        dest.write_bytes(base64.b64decode(raw_b64))
    else:
        _write_valid_mp4_stub(dest)
    dur, has_audio = _probe_media_meta(dest, 15.0)
    return {"stored_path": dest.as_posix(), "duration_sec": dur, "has_original_audio": has_audio}


def _extract_yt_video_id(url: str) -> str:
    for pat in (r"shorts/([a-zA-Z0-9_-]{6,})", r"v=([a-zA-Z0-9_-]{6,})", r"youtu\.be/([a-zA-Z0-9_-]{6,})"):
        m = re.search(pat, url)
        if m:
            return m.group(1)
    clean = re.sub(r"[^a-zA-Z0-9_-]", "", Path(url).stem)
    return clean[:16] if len(clean) >= 6 else "shorts_clone"


async def _download_or_stub_video(channel_id: str, url: str, video_id: str) -> str:
    safe_ch = re.sub(r"[^a-zA-Z0-9._-]", "_", channel_id) or "default"
    dl_dir = Path("assets/channel_media") / safe_ch
    dl_dir.mkdir(parents=True, exist_ok=True)
    try:
        dl = YouTubeDownloader(download_dir=dl_dir.as_posix(), timeout_sec=45.0)
        path_str = await dl.download(url, kind="video")
        if path_str and Path(path_str).is_file():
            return Path(path_str).as_posix()
    except Exception:
        pass
    hook = Path("assets/video/hook.mp4")
    dest = dl_dir / f"{video_id}.mp4"
    if hook.is_file() and hook.stat().st_size > 256:
        shutil.copy2(hook, dest)
    elif not dest.is_file():
        _write_valid_mp4_stub(dest)
    return dest.as_posix()


async def _fetch_yt_transcript(video_id: str) -> str:
    try:
        res = await TranscriptProvider(target_language="tr").get_transcript(video_id)
        if res.text and res.text.strip():
            return res.text.strip()
    except Exception:
        pass
    return ""


def _apply_transcript_to_slots(
    slots: list[dict[str, object]], transcript: str, dur: float
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    words = transcript.split()
    total = max(1, len(slots))
    chunk_sz = max(1, (len(words) + total - 1) // total)
    cues: list[dict[str, object]] = []
    for i, s in enumerate(slots):
        part = " ".join(words[i * chunk_sz : (i + 1) * chunk_sz]).strip()
        if not part and words:
            part = words[-1]
        s["subtitle"] = part
        cues.append({
            "index": i + 1,
            "start_sec": float(str(s.get("start_sec", 0.0))),
            "end_sec": float(str(s.get("end_sec", round(dur, 1)))),
            "text": part,
        })
    return slots, cues


@router.post("/channels/{channel_id}/templates/from-url", status_code=status.HTTP_201_CREATED)
async def create_template_from_url(
    channel_id: str, payload: TemplateFromUrlRequest, request: Request
) -> dict[str, object]:
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    video_id = _extract_yt_video_id(payload.url.strip())
    video_path = await _download_or_stub_video(channel_id, payload.url.strip(), video_id)
    detected_dur, slots, has_orig_audio = _deconstruct_template_video(video_path, payload.duration_sec)
    narration = await _fetch_yt_transcript(video_id)
    cues: list[dict[str, object]] = []
    if narration:
        slots, cues = _apply_transcript_to_slots(slots, narration, detected_dur)
    title = payload.title.strip() or f"Shorts Klon #{video_id[:8]}"
    tpl = await repo.create_template(
        channel_id=channel_id,
        title=title,
        base_video_path=video_path,
        duration_sec=detected_dur,
        slots=slots,
        narration_script=narration,
    )
    if cues:
        tpl = await repo.update_template(channel_id, tpl.id, subtitle_cues=cues) or tpl
    tpl_dict = tpl.to_dict()
    tpl_dict["has_original_audio"] = has_orig_audio
    return {
        "template": tpl_dict,
        "extracted_cuts": len(slots),
        "transcript_found": bool(narration),
    }


@router.get("/channels/{channel_id}/templates")
async def list_channel_templates(channel_id: str, request: Request) -> dict[str, object]:
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    profile = await _get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    templates = await repo.list_templates(channel_id)
    presets = build_channel_nle_presets(profile)
    return {
        "channel_id": channel_id,
        "templates": [t.to_dict() for t in templates],
        "presets": presets,
        "voices": ELEVENLABS_VOICES,
        "elevenlabs_configured": bool(os.environ.get("ELEVENLABS_API_KEY")),
    }


@router.post("/channels/{channel_id}/templates", status_code=status.HTTP_201_CREATED)
async def create_channel_template(
    channel_id: str, payload: TemplateCreateRequest, request: Request
) -> dict[str, object]:
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    detected_dur, detected_slots, has_orig_audio = _deconstruct_template_video(
        payload.base_video_path, payload.duration_sec
    )
    slots = [asdict(s) for s in payload.slots] if payload.slots else detected_slots
    tpl = await repo.create_template(
        channel_id=channel_id,
        title=payload.title.strip(),
        base_video_path=payload.base_video_path.strip(),
        duration_sec=detected_dur,
        slots=slots,
        narration_script=payload.narration_script.strip(),
        voice_id=payload.voice_id.strip() or "21m00Tcm4TlvDq8ikWAM",
    )
    tpl_dict = tpl.to_dict()
    tpl_dict["has_original_audio"] = has_orig_audio
    return {"template": tpl_dict, "voices": ELEVENLABS_VOICES}


async def _ensure_template(
    repo: ChannelRepository, channel_id: str, template_id: str, title: str = "Serbest Kurgu"
) -> Optional[ChannelTemplate]:
    if template_id.startswith("free_") and not re.fullmatch(r"free_[a-zA-Z0-9_-]{1,64}", template_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Geçersiz şablon kimliği"
        )
    tpl = await repo.get_template(channel_id, template_id)
    if tpl is None and template_id.startswith("free_"):
        tpl = await repo.create_template(
            channel_id=channel_id,
            title=title or "Serbest Kurgu",
            base_video_path="",
            duration_sec=30.0,
            slots=_default_template_slots(30.0),
            template_id=template_id,
        )
    return tpl


@router.post("/channels/{channel_id}/templates/{template_id}/update")
async def update_channel_template(
    channel_id: str, template_id: str, payload: TemplateUpdateRequest, request: Request
) -> dict[str, object]:
    repo = _repo(request)
    await _ensure_template(repo, channel_id, template_id, title=payload.title or "Serbest Kurgu")
    slots = [asdict(s) for s in payload.slots] if payload.slots is not None else None
    updated = await repo.update_template(
        channel_id,
        template_id,
        title=payload.title,
        duration_sec=payload.duration_sec,
        slots=slots,
        narration_script=payload.narration_script,
        subtitle_cues=payload.subtitle_cues,
        voice_id=payload.voice_id,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Şablon bulunamadı")
    return {"template": updated.to_dict()}


@router.delete("/channels/{channel_id}/templates/{template_id}")
async def delete_channel_template(
    channel_id: str, template_id: str, request: Request
) -> dict[str, str]:
    deleted = await _repo(request).delete_template(channel_id, template_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Silinecek şablon bulunamadı")
    return {"status": "deleted", "template_id": template_id}


SHOT_SPECS: tuple[tuple[str, str], ...] = (
    (
        "Extreme close-up vertical 9:16 macro shot, dramatic low-key rim lighting, high-contrast visual hook",
        "shocking opening macro detail locking viewer attention in first 2 seconds",
    ),
    (
        "Medium eye-level vertical 9:16 shot, tense atmospheric shadows, cold cinematic color grading",
        "hidden tension and problematic reality revealed in the environment",
    ),
    (
        "Overhead flat-lay vertical 9:16 composition, glowing holographic data lines and precision details",
        "undeniable analytical evidence and sharp geometric visual proof",
    ),
    (
        "Split-lighting vertical 9:16 frame, stark contrast between old and modern elements, deep shadows",
        "side-by-side paradigm shift between outdated method and new reality",
    ),
    (
        "35mm dynamic dolly-in vertical 9:16 shot, exposed intricate internal mechanism, volumetric light beams",
        "core internal mechanism operating in razor-sharp micro detail",
    ),
    (
        "Dutch-angle dramatic vertical 9:16 perspective, unexpected reveal in foreground, neon accent rim light",
        "plot twist visual counter-evidence breaking conventional expectations",
    ),
    (
        "Wide low-angle hero vertical 9:16 shot, intense golden and cyan volumetric lighting, maximum visual impact",
        "climactic turning point with epic scale and dramatic illumination",
    ),
    (
        "Symmetrical golden-ratio vertical 9:16 studio frame, clean minimalist depth of field, razor-sharp focus",
        "resolved master composition leaving a lasting impression for loop transition",
    ),
)

STORY_BEATS: tuple[tuple[str, str], ...] = (
    ("Kanca: Alışılmışı Kıran Görsel Şok", "Dikey 9:16 yakın plan, 1.3x hızlı yaklaşma, yüksek kontrast sinematik aydınlatma"),
    ("Gizli Problem & Agitasyon", "Göz seviyesi sabit kadraj, hafif titreşim efekti, perde arkasındaki gerilimi vurgulayan soğuk palet"),
    ("Şok Edici İstatistik / Veri", "Hızlı kesme, 9:16 veri katmanı, parlayan optik çizgiler ve somut kanıt gösterimi"),
    ("Zıtlık Karşılaştırması", "Dikey bölünmüş kompozisyon, eski yöntem ile yeni gerçeklik arasındaki çarpıcı kontrast"),
    ("Mekanizma Analizi", "Makro yakın plan, iç mekanizmaya odaklanan dinamik kaydırma (dolly-in), teknik mikro detay"),
    ("Ters Köşe Kanıtı", "Hızlı geçiş (whip pan), izleyicinin ezberini bozan beklenmedik görsel kanıt karesi"),
    ("Zirve Noktası (Climax)", "Kurgunun en yüksek görsel enerjisi, dramatik ışık patlaması ve merkezi odaklanma"),
    ("Çözüm & Büyük Çıkarım", "Merkezi altın oran yerleşimi, sade ve güçlü stüdyo ışığı, akılda kalıcı kompozisyon"),
    ("Tutunma Döngüsü (Loop)", "Videonun açılış karesine bağlanan döngüsel hareket, tekrar izletmeyi maksimize eden ritim"),
    ("Kapanış & Yorum Çağrısı", "Son sahne, izleyiciyi doğrudan soruyla yorum yazmaya iten net kapanış kadrajı"),
)


def _split_topic_hook(topic: str) -> tuple[str, str]:
    for sep in (" — ", " - "):
        if sep in topic:
            left, right = topic.split(sep, 1)
            return left.strip() or topic.strip(), right.strip()
    return topic.strip(), ""


def _slot_subtitle_by_role(
    idx: int,
    main_topic: str,
    hook_hint: str,
    niche: str,
    style: str,
) -> str:
    templates = (
        f"{main_topic}{f' ({hook_hint})' if hook_hint else ''} dosyasında herkesin gözden kaçırdığı o ilk kritik gerçek.",
        f"Çünkü {niche} dünyasında perde arkasında işleyen asıl mekanizma tahmin edilenden çok farklı.",
        f"{main_topic} araştırmalarında ortaya çıkan bu somut göstergeler tüm ezberleri bozuyor.",
        f"Eski yöntemleri takip edenler kaybederken, yeni {style} yaklaşımını çözenler hızla öne geçiyor.",
        f"İşin sırrı, {main_topic} sürecini doğrudan yönlendiren bu temel dinamikte saklı.",
        f"Çoğu kişinin gözden kaçırdığı bu beklenmedik kırılma, {main_topic} tablosunu baştan yazıyor.",
        f"İşte {niche} analizinde tüm dengeleri değiştiren o zirve noktası ve kritik eşik.",
        f"Doğru stratejiyi benimsediğinizde {main_topic} konusundaki tüm parçalar yerine oturuyor.",
        f"{main_topic} dosyasının açılış karesine döndüğümüzde tablo kusursuzca netleşiyor.",
        f"Peki sizce {main_topic} ve {niche} alanındaki bu gelişme nereye varacak? Yorumlarda tartışalım.",
    )
    return templates[idx % len(templates)]


def _build_slot_content(
    idx: int,
    role_label: str,
    base_directive: str,
    seg_dur: float,
    main_topic: str,
    hook_hint: str,
    profile: ChannelProfile,
    instruction: str = "",
) -> tuple[str, str, str]:
    target_words = max(4, int(round(seg_dur * 2.4)))
    niche = profile.niche_label
    style = profile.content_style

    sub = _slot_subtitle_by_role(idx, main_topic, hook_hint, niche, style)
    directive = f"{base_directive} | Süre: {seg_dur:.1f}s (~{target_words} kelime) | Niş: {niche} ({style})"
    if instruction.strip():
        directive = f"{directive} | Not: {instruction.strip()}"
        sub = f"{sub} ({instruction.strip()})"

    cam_spec, action_focus = SHOT_SPECS[idx % len(SHOT_SPECS)]
    prompt = (
        f"{cam_spec}, {profile.visual_subject_en} illustrating {main_topic}, scene {idx + 1} ({role_label}): "
        f"{action_focus}, {niche} visual context, hyperdetailed 8k commercial photography, photorealistic "
        f"--ar 9:16 --style raw --v 6.0 --no text, watermark, letters, typography, blurry, lowres"
    )
    return sub, directive, prompt


def _resolve_slot_timing_and_label(
    idx: int,
    count: int,
    dur: float,
    step: float,
    cursor: float,
    prev: dict[str, object],
    preserve: bool,
) -> tuple[float, float, str, str]:
    default_label, base_directive = STORY_BEATS[idx % len(STORY_BEATS)]
    if preserve:
        start_t = float(str(prev.get("start_sec", round(cursor, 1))))
        end_t = float(str(prev.get("end_sec", round(min(dur, cursor + step), 1) if idx < count - 1 else dur)))
        raw_lbl = str(prev.get("label") or f"#{idx + 1} {default_label}").strip()
        clean_role = re.sub(r"^#\d+\s*", "", raw_lbl).strip() or default_label
        full_label = raw_lbl if raw_lbl.startswith("#") else f"#{idx + 1} {clean_role}"
    else:
        start_t = round(cursor, 1)
        end_t = round(min(dur, cursor + step), 1) if idx < count - 1 else dur
        clean_role = default_label
        full_label = f"#{idx + 1} {default_label}"
    end_safe = max(round(start_t + 0.5, 1), end_t)
    return start_t, end_safe, full_label, base_directive


def _generate_mathematical_storyboard(
    profile: ChannelProfile,
    topic: str,
    duration_sec: float,
    slot_count: Optional[int] = None,
    tone: str = "energetic",
    existing_slots: Optional[list[dict[str, object]]] = None,
) -> tuple[list[dict[str, object]], str, list[dict[str, object]], str, str, str]:
    dur = round(max(6.0, duration_sec), 1)
    preserve = bool(slot_count is None and existing_slots and len(existing_slots) > 0)
    base_list = list(existing_slots or [])
    count = len(base_list) if preserve else max(4, min(16, slot_count if slot_count is not None else 10))
    step = round(dur / count, 1)

    main_topic, hook_hint = _split_topic_hook(topic)
    viral_formula = "Alışılmışı Kıran Kanca (0-2s) -> Şok Edici Gerçek -> Mikro Kanıtlar -> Çözüm & Yorum Tetikleyici"
    pacing_cadence = f"~{round(dur / count, 1)}s/kesim ({count} Sahne, {tone})"

    slots: list[dict[str, object]] = []
    cues: list[dict[str, object]] = []
    narration_parts: list[str] = []

    cursor = 0.0
    for i in range(count):
        prev = base_list[i] if preserve else {}
        start_t, end_safe, full_label, base_directive = _resolve_slot_timing_and_label(
            i, count, dur, step, cursor, prev, preserve
        )
        cursor = end_safe
        seg_dur = max(0.5, round(end_safe - start_t, 1))
        role_clean = re.sub(r"^#\d+\s*", "", full_label).strip()
        sent, directive, prompt = _build_slot_content(
            i, role_clean, base_directive, seg_dur, main_topic, hook_hint, profile
        )
        narration_parts.append(sent)

        slots.append({
            "slot_id": str(prev.get("slot_id") or f"slot_{i + 1}"),
            "label": full_label,
            "media_type": str(prev.get("media_type") or ("image" if i % 3 != 1 else "video")),
            "media_path": str(prev.get("media_path") or ""),
            "media_type_b": str(prev.get("media_type_b") or "image"),
            "media_path_b": str(prev.get("media_path_b") or ""),
            "start_sec": start_t,
            "end_sec": end_safe,
            "layout": str(prev.get("layout")) if prev.get("layout") in _VALID_LAYOUTS else "fullscreen",
            "transition": str(prev.get("transition") or ("zoom", "crossfade", "whip", "cut")[i % 4]),
            "motionEffect": str(prev.get("motionEffect") or ("zoom_in", "zoom_out", "pulse")[i % 3]),
            "keepTemplateAudio": bool(prev.get("keepTemplateAudio", True)),
            "fitMode": str(prev.get("fitMode") or "cover"),
            "prompt": prompt,
            "directive": directive,
            "subtitle": sent,
        })
        cues.append({
            "index": i + 1,
            "start_sec": start_t,
            "end_sec": end_safe,
            "text": sent,
        })

    full_narration = " ".join(narration_parts)
    return slots, full_narration, cues, profile.audience, viral_formula, pacing_cadence


def _apply_llm_json_items(
    parsed: list[object],
    slots: list[dict[str, object]],
) -> tuple[list[dict[str, object]], str, list[dict[str, object]]]:
    cues: list[dict[str, object]] = []
    parts: list[str] = []
    for i, slot in enumerate(slots):
        raw_item = parsed[i] if i < len(parsed) else None
        item: dict[str, object] = raw_item if isinstance(raw_item, dict) else {}
        sub = str(item.get("subtitle") or slot.get("subtitle") or "").replace("*", "").strip()
        direc = str(item.get("directive") or slot.get("directive") or "").replace("*", "").strip()
        prm = str(item.get("prompt") or slot.get("prompt") or "").strip()
        if prm and "--ar 9:16" not in prm:
            prm = f"{prm} --ar 9:16 --style raw --v 6.0 --no text, letters"
        slot["subtitle"] = sub
        slot["directive"] = direc
        slot["prompt"] = prm
        parts.append(sub)
        cues.append({
            "index": i + 1,
            "start_sec": float(str(slot.get("start_sec", 0.0))),
            "end_sec": float(str(slot.get("end_sec", 1.0))),
            "text": sub,
        })
    return slots, " ".join(parts), cues


def _apply_llm_response_to_slots(
    raw_text: str,
    slots: list[dict[str, object]],
    dur: float,
) -> tuple[list[dict[str, object]], str, list[dict[str, object]]]:
    cleaned = raw_text.strip()
    match = re.search(r"\[.*\]", cleaned, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, list) and len(parsed) > 0:
                return _apply_llm_json_items(parsed, slots)
        except Exception as e:
            logger.warning("storyboard_json_parse_fallback", error=str(e))
    plain = cleaned.replace("*", "").strip()
    cues = _build_template_cues(plain, dur)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", plain) if s.strip()]
    for i, slot in enumerate(slots):
        if i < len(sentences):
            slot["subtitle"] = sentences[i]
    return slots, plain, cues


@router.post("/channels/{channel_id}/templates/{template_id}/analyze")
async def analyze_channel_template(
    channel_id: str, template_id: str, payload: TemplateAnalyzeRequest, request: Request
) -> dict[str, object]:
    """Şablonun süresine, medya katmanlarına ve kanal profiline göre AI seslendirme + altyazı kurgusu çıkarır."""
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    tpl = await _ensure_template(repo, channel_id, template_id, title=payload.topic or "Serbest Kurgu")
    if channel is None or tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kanal veya şablon bulunamadı")

    profile = await _get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    topic = payload.topic.strip() or tpl.title
    slots, narration, cues, target_aud, viral_form, pacing = _generate_mathematical_storyboard(
        profile=profile,
        topic=topic,
        duration_sec=tpl.duration_sec,
        slot_count=payload.slot_count,
        tone=payload.tone,
        existing_slots=tpl.slots,
    )

    ai_mode = "fallback"
    ai_notice = "Yapay zeka anahtarı bağlı değil, kurgu taslak modunda üretildi."
    llm = _resolve_chat_llm(request)
    if llm is not None:
        scene_specs = [
            f"({i + 1}, {s.get('label')}, {round(float(str(s.get('end_sec', 1.0))) - float(str(s.get('start_sec', 0.0))), 1)}s, "
            f"~{max(4, int(round((float(str(s.get('end_sec', 1.0))) - float(str(s.get('start_sec', 0.0)))) * 2.4)))} kelime)"
            for i, s in enumerate(slots)
        ]
        titles_ctx = f"Referans Başlıklar: {', '.join(profile.top_titles[:4])}. " if profile.top_titles else ""
        prompt_req = (
            f"Kanal: {channel.name}. Niş: {profile.niche_label} ({profile.content_style}). "
            f"Hedef Kitle: {profile.audience}. Ton: {profile.tone or payload.tone}. {titles_ctx}"
            f"Konu: {topic}. Sahneler: {'; '.join(scene_specs)}. "
            "Yıldız (*) veya emoji kullanmadan, her sahne için "
            '{"subtitle": "Türkçe seslendirme cümlesi", "directive": "Türkçe kamera/kurgu direktifi", '
            '"prompt": "Detailed English 9:16 visual generation prompt ending with --ar 9:16 --style raw --v 6.0 --no text, letters"} '
            f"formatında {len(slots)} elemanlı bir JSON dizisi ([...]) döndür."
        )
        try:
            res = await llm.generate_text(prompt_req)
            if res.text.strip():
                slots, narration, cues = _apply_llm_response_to_slots(res.text, slots, tpl.duration_sec)
                ai_mode = "llm"
                ai_notice = "Yapay zeka kurgu motoru ile üretildi."
        except Exception as e:
            logger.warning("storyboard_llm_failed", error=str(e), channel_id=channel_id)
            ai_mode = "llm_failed"
            ai_notice = "Yapay zeka servisi yanıt veremedi, taslak kurguya dönüldü."

    updated = await repo.update_template(
        channel_id,
        template_id,
        slots=slots,
        narration_script=narration,
        subtitle_cues=cues,
    )
    return {
        "template": (updated or tpl).to_dict(),
        "narration_script": narration,
        "subtitle_cues": cues,
        "target_audience": target_aud,
        "viral_formula": viral_form,
        "pacing_cadence": pacing,
        "ai_mode": ai_mode,
        "ai_notice": ai_notice,
    }


@router.post("/channels/{channel_id}/templates/{template_id}/regenerate-slot")
async def regenerate_template_slot(
    channel_id: str, template_id: str, payload: SlotRegenerateRequest, request: Request
) -> dict[str, object]:
    """Tek bir sahnenin altyazısını, kamera direktifini ve İngilizce 9:16 görsel promptunu yeniler."""
    repo = _repo(request)
    channel = await repo.get_by_id(channel_id)
    tpl = await _ensure_template(repo, channel_id, template_id, title=payload.topic or "Serbest Kurgu")
    if channel is None or tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kanal veya şablon bulunamadı")

    slots = [dict(s) for s in tpl.slots]
    if not slots:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Şablonda sahne bulunamadı")

    profile = await _get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    idx = max(0, min(len(slots) - 1, payload.slot_index))
    target_slot = slots[idx]
    topic = payload.topic.strip() or tpl.title
    main_topic, hook_hint = _split_topic_hook(topic)

    start_t = float(str(target_slot.get("start_sec", 0.0)))
    end_t = float(str(target_slot.get("end_sec", start_t + 2.5)))
    seg_dur = max(0.5, round(end_t - start_t, 1))
    role_clean = re.sub(r"^#\d+\s*", "", str(target_slot.get("label") or f"Sahne {idx + 1}")).strip()
    _, base_directive = STORY_BEATS[(idx + 3) % len(STORY_BEATS)]

    sub, direc, prm = _build_slot_content(
        idx + 3, role_clean, base_directive, seg_dur, main_topic, hook_hint, profile, payload.instruction
    )
    ai_mode = "fallback"
    ai_notice = "Yapay zeka anahtarı bağlı değil, sahne taslak modunda yenilendi."
    llm = _resolve_chat_llm(request)
    if llm is not None:
        try:
            titles_ref = f"Referans: {profile.top_titles[0]}. " if profile.top_titles else ""
            res = await llm.generate_text(
                f"Kanal: {channel.name}. Niş: {profile.niche_label} ({profile.content_style}). {titles_ref}"
                f"Konu: {topic}. Sahne #{idx + 1} ({role_clean}, {seg_dur}s). "
                f"Kullanıcı revize notu: {payload.instruction or 'Daha vurucu ve özgün yap'}. "
                "Yıldız (*) veya emoji olmadan tek elemanlı JSON dizisi döndür: "
                '[{"subtitle": "Türkçe seslendirme", "directive": "Türkçe kamera/kurgu", '
                '"prompt": "English 9:16 prompt --ar 9:16 --style raw --v 6.0 --no text, letters"}]'
            )
            single_slots, _, _ = _apply_llm_response_to_slots(res.text, [dict(target_slot)], seg_dur)
            sub = str(single_slots[0].get("subtitle") or sub)
            direc = str(single_slots[0].get("directive") or direc)
            prm = str(single_slots[0].get("prompt") or prm)
            ai_mode = "llm"
            ai_notice = "Sahne yapay zeka ile başarıyla yenilendi."
        except Exception as e:
            logger.warning("regenerate_slot_llm_failed", error=str(e), channel_id=channel_id, slot_idx=idx)
            ai_mode = "llm_failed"
            ai_notice = "Yapay zeka servisi yanıt veremedi, taslak sahneye dönüldü."

    target_slot["subtitle"] = sub
    target_slot["directive"] = direc
    target_slot["prompt"] = prm
    slots[idx] = target_slot

    cues = [
        {
            "index": i + 1,
            "start_sec": float(str(s.get("start_sec", 0.0))),
            "end_sec": float(str(s.get("end_sec", 1.0))),
            "text": str(s.get("subtitle") or ""),
        }
        for i, s in enumerate(slots)
    ]
    narration = " ".join(str(s.get("subtitle") or "") for s in slots if str(s.get("subtitle") or "").strip())
    updated = await repo.update_template(
        channel_id, template_id, slots=slots, narration_script=narration, subtitle_cues=cues
    )
    return {
        "template": (updated or tpl).to_dict(),
        "slot_index": idx,
        "slot": target_slot,
        "ai_mode": ai_mode,
        "ai_notice": ai_notice,
    }


@router.post("/channels/{channel_id}/templates/{template_id}/tts")
async def synthesize_template_voice(
    channel_id: str, template_id: str, payload: TemplateTtsOnlyRequest, request: Request
) -> dict[str, object]:
    """Şablon metnini ElevenLabs ile seslendirir ve ses dosyasını şablona bağlar."""
    repo = _repo(request)
    tpl = await _ensure_template(repo, channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Şablon bulunamadı")

    narration = (payload.narration_script or tpl.narration_script or tpl.title).strip()
    voice_id = (payload.voice_id or tpl.voice_id or "21m00Tcm4TlvDq8ikWAM").strip()

    audio_res = await generate_audio(
        AudioRequest(script_id=tpl.id, text=narration, voice_id=voice_id, subtitle_style=payload.subtitle_style),
        request,
    )
    audio_path = str(audio_res.get("audio_path") or f"cache_audio/{tpl.id}.wav")
    ass_path = str(audio_res.get("ass_path") or f"cache_audio/{tpl.id}.ass")
    dur = float(str(audio_res.get("duration_seconds") or tpl.duration_sec))
    cues = _build_template_cues(narration, dur)

    updated = await repo.update_template(
        channel_id,
        template_id,
        narration_script=narration,
        subtitle_cues=cues,
        voice_id=voice_id,
        audio_path=audio_path,
        ass_path=ass_path,
    )
    return {
        "template": (updated or tpl).to_dict(),
        "audio_path": audio_path,
        "ass_path": ass_path,
        "duration_seconds": dur,
    }


_FFMPEG_LOG_TAIL_CHARS = 800


def _template_slot_clips(slots: list[dict[str, object]], fallback_sec: float) -> list[SlotClip]:
    """Şablon slotlarını derleyici girdisine çevirir; slot yoksa tüm süreyi kapsayan tek boş klip üretir."""
    clips = [
        SlotClip(
            start_sec=float(str(s.get("start_sec", 0.0))),
            end_sec=float(str(s.get("end_sec", fallback_sec))),
            layout=str(s.get("layout")) if s.get("layout") in _VALID_LAYOUTS else "fullscreen",
            transition=str(s.get("transition") or "crossfade"),
            motion=str(s.get("motionEffect") or "none"),
            keep_template_audio=s.get("keepTemplateAudio") is not False,
            # shortcut: yalnız B dolu (A boş) split slotu medyayı üst yarıya koyar; gerekirse konum korunarak taşınır.
            media=tuple(p for p in (str(s.get("media_path") or ""), str(s.get("media_path_b") or "")) if p),
        )
        for s in slots
    ]
    return clips or [SlotClip(0.0, max(fallback_sec, MIN_CLIP_SEC))]


async def _run_render_ffmpeg(cmd: list[str], required_inputs: list[str], output_path: str) -> None:
    """Gerçek FFmpeg render'ı çalıştırır; ön koşul veya çıktı hatasında sahte dosya yazmadan hata fırlatır."""
    if not shutil.which("ffmpeg"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FFmpeg bulunamadı. Render için FFmpeg kurulu ve PATH üzerinde olmalıdır.",
        )
    missing = [Path(p).name for p in required_inputs if not Path(p).is_file()]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Render için eksik medya dosyası: {', '.join(missing)}",
        )
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size <= 0:
        logger.warning(
            "template_render_failed",
            returncode=proc.returncode,
            stderr_tail=stderr.decode("utf-8", errors="replace")[-_FFMPEG_LOG_TAIL_CHARS:],
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"FFmpeg render başarısız oldu (çıkış kodu {proc.returncode}). Ayrıntılar günlükte.",
        )


@dataclass(frozen=True)
class _PreparedTemplateRender:
    channel_id: str
    template_id: str
    narration: str
    voice_id: str
    audio_path: str
    ass_path: str
    dur: float
    cues: list[dict[str, object]]
    clips: list[SlotClip]
    prof: RenderProfile
    encoder: str
    total_sec: float
    mode: Literal["blueprint", "broll"]
    base_video: str
    mix: AudioMixSpec
    required_inputs: list[str]
    out_rel: str


def _validate_render_inputs(
    tpl: ChannelTemplate,
    clips: list[SlotClip],
    audio_path: str,
    mode: Literal["blueprint", "broll"],
) -> tuple[bool, list[str]]:
    has_slot_media = any(c.media for c in clips)
    use_base = bool(tpl.base_video_path) and mode == "blueprint"
    if not has_slot_media and not use_base:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Render için en az bir sahne medyası gerekir (B-Roll modunda referans video kullanılmaz).",
        )
    required = [audio_path]
    for clip in clips:
        required.extend(clip.media)
    if use_base:
        required.append(tpl.base_video_path)
    missing = [Path(p).name for p in required if not Path(p).is_file()]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Render için eksik medya dosyası: {', '.join(missing)}",
        )
    return use_base, required


async def _prepare_template_render(
    channel_id: str,
    template_id: str,
    payload: TemplateTtsRequest,
    request: Request,
) -> tuple[ChannelRepository, ChannelTemplate, _PreparedTemplateRender]:
    repo = _repo(request)
    tpl = await _ensure_template(repo, channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Şablon bulunamadı")
    if not shutil.which("ffmpeg"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FFmpeg bulunamadı. Render için FFmpeg kurulu ve PATH üzerinde olmalıdır.",
        )

    narration = (payload.narration_script or tpl.narration_script or tpl.title).strip()
    voice_id = (payload.voice_id or tpl.voice_id or "21m00Tcm4TlvDq8ikWAM").strip()
    audio_res = await generate_audio(
        AudioRequest(script_id=tpl.id, text=narration, voice_id=voice_id, subtitle_style=payload.subtitle_style),
        request,
    )
    audio_path = str(audio_res.get("audio_path") or f"cache_audio/{tpl.id}.wav")
    ass_path = str(audio_res.get("ass_path") or f"cache_audio/{tpl.id}.ass")
    dur = float(str(audio_res.get("duration_seconds") or tpl.duration_sec))
    cues = _build_template_cues(narration, dur)

    clips = _template_slot_clips(tpl.slots, dur)
    use_base, required = _validate_render_inputs(tpl, clips, audio_path, payload.mode)

    prof = RenderProfile.FINAL if payload.profile.upper() == "FINAL" else RenderProfile.DRAFT
    encoder = await _resolve_active_encoder(payload.profile, request)
    total_sec = max(c.end_sec for c in clips)
    template_audio = (
        use_base
        and payload.original_audio
        and payload.template_volume > 0
        and await asyncio.to_thread(has_audio_stream, tpl.base_video_path)
    )
    mix = AudioMixSpec(
        template_volume=payload.template_volume / 100,
        voice_volume=payload.voice_volume / 100,
        duck=payload.auto_ducking,
        template_available=template_audio,
    )
    out_rel = f"renders/{tpl.id}_reels.mp4"
    prep = _PreparedTemplateRender(
        channel_id=channel_id,
        template_id=template_id,
        narration=narration,
        voice_id=voice_id,
        audio_path=audio_path,
        ass_path=ass_path,
        dur=dur,
        cues=cues,
        clips=clips,
        prof=prof,
        encoder=encoder,
        total_sec=total_sec,
        mode=payload.mode,
        base_video=tpl.base_video_path if use_base else "",
        mix=mix,
        required_inputs=required,
        out_rel=out_rel,
    )
    return repo, tpl, prep


def _build_template_cmd(prep: _PreparedTemplateRender, encoder_override: str | None = None) -> list[str]:
    if prep.prof == RenderProfile.DRAFT and encoder_override is None:
        compiler = TimelineCompiler(prep.prof)
    else:
        eff = encoder_override or prep.encoder
        compiler = TimelineCompiler(prep.prof, encoder=eff)
    return compiler.build(
        prep.clips,
        audio_path=prep.audio_path,
        ass_path=prep.ass_path,
        output_path=prep.out_rel,
        total_sec=prep.total_sec,
        mode=prep.mode,
        base_video=prep.base_video,
        mix=prep.mix,
    )


async def _ensure_job_repo(request: Request) -> JobRepository:
    existing = getattr(request.app.state, "job_repo", None)
    if isinstance(existing, JobRepository):
        return existing
    db = getattr(request.app.state, "db", None)
    if not isinstance(db, Database):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Veritabanı başlatılmamış (DB not initialized in app.state)",
        )
    job_repo = JobRepository(db)
    await job_repo.init_table()
    request.app.state.job_repo = job_repo
    return job_repo


async def _emit_template_job_progress(
    job_id: str,
    prep: _PreparedTemplateRender,
    profile_label: str,
    pct: int,
    job_repo: JobRepository,
    broker: EventBroker | None,
) -> None:
    step = f"Kareler işleniyor: %{pct}"
    with contextlib.suppress(JobStateError):
        await job_repo.update(job_id, JobStatus.RENDERING, progress_pct=pct, current_step=step)
    if broker:
        broker.broadcast("job_progress", {
            "job_id": job_id,
            "channel_id": prep.channel_id,
            "template_id": prep.template_id,
            "profile": profile_label,
            "status": "RENDERING",
            "progress": pct,
            "step": step,
        })


async def _run_template_ffmpeg_once(
    cmd: list[str],
    prep: _PreparedTemplateRender,
    profile_label: str,
    job_id: str,
    cpu_budget: asyncio.Semaphore,
    job_repo: JobRepository,
    broker: EventBroker | None,
) -> None:
    runner = FFmpegRunner(cpu_budget=cpu_budget, target_duration_sec=prep.total_sec)
    async for evt in runner.run(cmd, prep.out_rel):
        if isinstance(evt, RenderProgress):
            pct = min(99, max(6, int(round(evt.progress))))
            await _emit_template_job_progress(job_id, prep, profile_label, pct, job_repo, broker)


async def _run_template_ffmpeg_with_fallback(
    prep: _PreparedTemplateRender,
    profile_label: str,
    job_id: str,
    cpu_budget: asyncio.Semaphore,
    job_repo: JobRepository,
    broker: EventBroker | None,
) -> None:
    Path(prep.out_rel).parent.mkdir(parents=True, exist_ok=True)
    try:
        await _run_template_ffmpeg_once(
            _build_template_cmd(prep), prep, profile_label, job_id, cpu_budget, job_repo, broker
        )
    except RenderFailed as err:
        if isinstance(err, (RenderTimeout, RenderStalled)) or prep.prof != RenderProfile.FINAL or prep.encoder == "libx264":
            raise
        logger.warning("template_job_gpu_fallback", failed_encoder=prep.encoder, error=str(err))
        await _run_template_ffmpeg_once(
            _build_template_cmd(prep, encoder_override="libx264"),
            prep,
            profile_label,
            job_id,
            cpu_budget,
            job_repo,
            broker,
        )


async def _mark_template_job_failed(
    job_id: str,
    prep: _PreparedTemplateRender,
    exc: Exception,
    job_repo: JobRepository,
    broker: EventBroker | None,
) -> None:
    current = await job_repo.get(job_id)
    if current is not None and current.status in TERMINAL_STATUSES:
        return
    msg = str(exc)[:300]
    with contextlib.suppress(JobStateError):
        await job_repo.update(job_id, JobStatus.FAILED, current_step="Hata", error_message=msg)
    if broker:
        broker.broadcast("job_failed", {
            "job_id": job_id,
            "channel_id": prep.channel_id,
            "template_id": prep.template_id,
            "status": "FAILED",
            "error": msg,
        })


async def _run_template_render_job(
    job_id: str,
    prep: _PreparedTemplateRender,
    profile_label: str,
    repo: ChannelRepository,
    job_repo: JobRepository,
    broker: EventBroker | None,
    cpu_budget: asyncio.Semaphore,
    running_jobs: object = None,
) -> None:
    try:
        await _run_template_ffmpeg_with_fallback(prep, profile_label, job_id, cpu_budget, job_repo, broker)
        await repo.update_template(prep.channel_id, prep.template_id, rendered_output_path=prep.out_rel)
        await job_repo.update(
            job_id, JobStatus.COMPLETED, progress_pct=100, current_step="Tamamlandı", output_path=prep.out_rel
        )
        if broker:
            broker.broadcast("job_completed", {
                "job_id": job_id,
                "channel_id": prep.channel_id,
                "template_id": prep.template_id,
                "status": "COMPLETED",
                "output_path": prep.out_rel,
                "audio_path": prep.audio_path,
            })
    except asyncio.CancelledError:
        await _handle_render_cancellation(job_id, job_repo, broker)
        raise
    except Exception as exc:
        await _mark_template_job_failed(job_id, prep, exc, job_repo, broker)
    finally:
        if isinstance(running_jobs, dict):
            running_jobs.pop(job_id, None)


@router.post("/channels/{channel_id}/templates/{template_id}/render")
async def synthesize_and_render_template(
    channel_id: str, template_id: str, payload: TemplateTtsRequest, request: Request
) -> dict[str, object]:
    """Şablon metnini ElevenLabs ile seslendirir, .ass altyazıyı üretir ve medya katmanlarıyla Reels/Shorts MP4 derler."""
    repo, tpl, prep = await _prepare_template_render(channel_id, template_id, payload, request)
    cmd = _build_template_cmd(prep)
    try:
        await _run_render_ffmpeg(cmd, prep.required_inputs, prep.out_rel)
    except HTTPException as exc:
        can_fallback = (
            exc.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
            and prep.prof == RenderProfile.FINAL
            and prep.encoder != "libx264"
        )
        if not can_fallback:
            raise
        logger.warning("template_gpu_encoder_fallback", failed_encoder=prep.encoder)
        cmd = _build_template_cmd(prep, encoder_override="libx264")
        await _run_render_ffmpeg(cmd, prep.required_inputs, prep.out_rel)

    updated = await repo.update_template(
        channel_id,
        template_id,
        duration_sec=prep.dur,
        narration_script=prep.narration,
        subtitle_cues=prep.cues,
        voice_id=prep.voice_id,
        audio_path=prep.audio_path,
        ass_path=prep.ass_path,
        rendered_output_path=prep.out_rel,
    )
    return {
        "template": (updated or tpl).to_dict(),
        "audio_path": prep.audio_path,
        "ass_path": prep.ass_path,
        "rendered_output_path": prep.out_rel,
        "duration_seconds": prep.dur,
        "ffmpeg_args_count": len(cmd),
    }


@router.post("/channels/{channel_id}/templates/{template_id}/render-job", status_code=status.HTTP_202_ACCEPTED)
async def start_template_render_job(
    channel_id: str, template_id: str, payload: TemplateTtsRequest, request: Request
) -> dict[str, object]:
    """Şablon render işini arka planda başlatır; ilerleme/tamamlanma olaylarını SSE üzerinden yayınlar."""
    repo, _tpl, prep = await _prepare_template_render(channel_id, template_id, payload, request)
    await repo.update_template(
        channel_id,
        template_id,
        duration_sec=prep.dur,
        narration_script=prep.narration,
        subtitle_cues=prep.cues,
        voice_id=prep.voice_id,
        audio_path=prep.audio_path,
        ass_path=prep.ass_path,
    )
    job_repo = await _ensure_job_repo(request)
    job_id = await job_repo.create()
    step = f"Render başlatıldı ({prep.encoder})"
    await job_repo.update(job_id, JobStatus.RENDERING, progress_pct=5, current_step=step)

    broker_obj = getattr(request.app.state, "event_broker", None)
    broker = broker_obj if isinstance(broker_obj, EventBroker) else None
    if broker:
        broker.broadcast("job_progress", {
            "job_id": job_id,
            "channel_id": channel_id,
            "template_id": template_id,
            "profile": payload.profile,
            "status": "RENDERING",
            "progress": 5,
            "step": step,
        })

    running_jobs = getattr(request.app.state, "running_jobs", None)
    if not isinstance(running_jobs, dict):
        running_jobs = {}
        request.app.state.running_jobs = running_jobs

    task = asyncio.create_task(
        _run_template_render_job(
            job_id, prep, payload.profile, repo, job_repo, broker, _get_cpu_budget(request), running_jobs
        )
    )
    running_jobs[job_id] = task

    return {
        "job_id": job_id,
        "status": "RENDERING",
        "progress": 5,
        "encoder": prep.encoder,
        "audio_path": prep.audio_path,
        "ass_path": prep.ass_path,
        "output_path": prep.out_rel,
    }

