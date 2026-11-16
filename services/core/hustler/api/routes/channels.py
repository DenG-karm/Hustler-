from __future__ import annotations

import json
import os
from pathlib import Path
import shutil

from fastapi import APIRouter, Depends, HTTPException, Request, status
import structlog

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_media import (
    ensure_template as _ensure_template,
    get_or_build_channel_profile,
    get_sfx_pack as _get_sfx_pack_impl,
    router as media_router,
)
from services.core.hustler.api.routes.channel_render import router as render_router
from services.core.hustler.api.routes.channel_schemas import (
    ELEVENLABS_VOICES,
    AiChatStateRequest,
    ChannelCreateRequest,
    ChannelProfileOverrideRequest,
    ChannelResponse,
    ChannelUpdateRequest,
    SystemConfigUpdateRequest,
    get_channel_repo,
    to_channel_response,
)
from services.core.hustler.api.routes.channel_storyboard import (
    SHOT_SPECS,
    _generate_mathematical_storyboard,
    router as storyboard_router,
)
from services.core.hustler.api.routes.pipeline import (
    _resolve_active_encoder,
    _resolve_chat_llm,
    _resolve_env_key,
)
from services.core.hustler.services.channel_profile import ChannelProfile
from services.core.hustler.services.channel_stats import fetch_channel_live_stats

logger = structlog.get_logger()

router = APIRouter(dependencies=[Depends(verify_token)])

__all__ = [
    "router",
    "ELEVENLABS_VOICES",
    "SHOT_SPECS",
    "_ensure_template",
    "_generate_mathematical_storyboard",
    "_persist_env_updates",
    "_resolve_active_encoder",
    "_resolve_chat_llm",
    "fetch_channel_live_stats",
]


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


@router.get("/channels/system-config")
async def get_system_config(request: Request) -> dict[str, object]:
    _ = get_channel_repo(request)
    return _build_system_config()


@router.post("/channels/system-config")
async def update_system_config(payload: SystemConfigUpdateRequest, request: Request) -> dict[str, object]:
    _ = get_channel_repo(request)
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
    pairs = await get_channel_repo(request).list_all_with_metrics()
    return [to_channel_response(channel, metrics) for channel, metrics in pairs]


@router.post("/channels", response_model=ChannelResponse, status_code=status.HTTP_201_CREATED)
async def create_channel(payload: ChannelCreateRequest, request: Request) -> ChannelResponse:
    """Yeni bir kanal kaydı oluşturur."""
    repo = get_channel_repo(request)
    channel = await repo.create(name=payload.name.strip(), channel_url=payload.channel_url.strip(), description=payload.description.strip())
    return to_channel_response(channel, await repo.get_metrics(channel.id))


@router.get("/channels/ai-chat")
async def get_ai_chat_state(request: Request, channel_id: str | None = None) -> dict[str, object]:
    """Kanalın veya genel çalışma alanının AI sohbet geçmişini SQLite'tan getirir."""
    repo = get_channel_repo(request)
    if channel_id:
        channel = await repo.get_by_id(channel_id)
        if channel is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
        return {"channel_id": channel_id, "chat_json": channel.ai_chat_json or "[]"}
    return {"channel_id": None, "chat_json": await repo.get_ai_chat_scope("__global__")}


@router.patch("/channels/ai-chat")
@router.post("/channels/ai-chat")
async def save_ai_chat_state(payload: AiChatStateRequest, request: Request) -> dict[str, object]:
    """Kanalın veya genel çalışma alanının AI sohbet geçmişini SQLite'a kaydeder."""
    repo = get_channel_repo(request)
    if payload.channel_id:
        updated = await repo.update_channel(payload.channel_id, ai_chat_json=payload.chat_json)
        if updated is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {payload.channel_id}")
        return {"channel_id": payload.channel_id, "chat_json": updated.ai_chat_json}
    return {"channel_id": None, "chat_json": await repo.save_ai_chat_scope("__global__", payload.chat_json)}


@router.get("/channels/sfx-pack")
async def get_sfx_pack_route(request: Request) -> dict[str, object]:
    return await _get_sfx_pack_impl(request)


@router.get("/channels/{channel_id}", response_model=ChannelResponse)
async def get_channel_detail(channel_id: str, request: Request) -> ChannelResponse:
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    return to_channel_response(channel, await repo.get_metrics(channel.id))


@router.patch("/channels/{channel_id}", response_model=ChannelResponse)
async def update_channel_detail(channel_id: str, payload: ChannelUpdateRequest, request: Request) -> ChannelResponse:
    """Kanalın AI özeti, AI sohbet geçmişi veya temel bilgilerini SQLite'ta günceller."""
    repo = get_channel_repo(request)
    updated = await repo.update_channel(
        channel_id,
        ai_summary=payload.ai_summary,
        ai_chat_json=payload.ai_chat_json,
        name=payload.name.strip() if payload.name is not None else None,
        description=payload.description.strip() if payload.description is not None else None,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    return to_channel_response(updated, await repo.get_metrics(updated.id))


@router.delete("/channels/{channel_id}")
async def delete_channel(channel_id: str, request: Request) -> dict[str, str]:
    if not await get_channel_repo(request).delete(channel_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Silinecek kanal bulunamadı: {channel_id}")
    return {"status": "deleted", "channel_id": channel_id}


@router.get("/channels/{channel_id}/live-stats")
async def get_channel_live_stats(channel_id: str, request: Request, refresh: bool = False) -> dict[str, object]:
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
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
    return {
        "channel_id": channel.id,
        "channel_name": channel.name,
        "channel_url": channel.channel_url,
        "description": channel.description,
        "ai_summary": channel.ai_summary,
        "created_at": channel.created_at,
        "live_data": live_data,
        "sqlite_metrics": await repo.get_metrics(channel.id),
    }


@router.get("/channels/{channel_id}/profile")
async def get_channel_profile_endpoint(channel_id: str, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    return (await get_or_build_channel_profile(repo, channel, request, force_refresh=False)).to_dict()


@router.post("/channels/{channel_id}/profile/refresh")
async def refresh_channel_profile_endpoint(channel_id: str, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    return (await get_or_build_channel_profile(repo, channel, request, force_refresh=True)).to_dict()


@router.post("/channels/{channel_id}/profile")
async def override_channel_profile_endpoint(channel_id: str, payload: ChannelProfileOverrideRequest, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    cur_dict = (await get_or_build_channel_profile(repo, channel, request, force_refresh=False)).to_dict()
    for field_name, val in (("niche_label", payload.niche_label), ("content_style", payload.content_style), ("audience", payload.audience), ("tone", payload.tone), ("visual_subject_en", payload.visual_subject_en)):
        if val is not None and val.strip():
            cur_dict[field_name] = val.strip()
    if payload.niche_keywords is not None:
        cur_dict["niche_keywords"] = [str(k).strip() for k in payload.niche_keywords if str(k).strip()]
    cur_dict["source"], cur_dict["confidence"] = "user_override", 1.0
    updated_profile = ChannelProfile.from_dict(cur_dict)
    await repo.save_profile(channel.id, json.dumps(updated_profile.to_dict(), ensure_ascii=False))
    return updated_profile.to_dict()


router.include_router(media_router)
router.include_router(storyboard_router)
router.include_router(render_router)
