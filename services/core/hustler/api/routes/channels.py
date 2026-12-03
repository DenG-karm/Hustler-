from __future__ import annotations

import json
import os
from pathlib import Path
import shutil

from fastapi import APIRouter, Depends, HTTPException, Request, status
import structlog

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_automation import router as automation_router
from services.core.hustler.api.routes.channel_media import (
    ensure_template as _ensure_template, get_or_build_channel_profile,
    get_sfx_pack as _get_sfx_pack_impl, preview_tts_voice as _preview_tts_voice_impl, router as media_router,
)
from services.core.hustler.api.routes.channel_produce import router as produce_router
from services.core.hustler.api.routes.channel_recipe import router as recipe_router
from services.core.hustler.api.routes.channel_render import router as render_router
from services.core.hustler.api.routes.channel_schemas import (
    ELEVENLABS_VOICES, AiChatStateRequest, ChannelCreateRequest, ChannelProfileOverrideRequest,
    ChannelResponse, ChannelStyleDnaRequest, ChannelUpdateRequest, OriginalPrototypeRequest,
    SystemConfigUpdateRequest, TtsPreviewRequest, get_channel_repo, to_channel_response,
)
from services.core.hustler.api.routes.channel_storyboard import SHOT_SPECS, _generate_mathematical_storyboard, router as storyboard_router
from services.core.hustler.api.routes.pipeline import _resolve_active_encoder, _resolve_chat_llm, _resolve_env_key
from services.core.hustler.services.channel_profile import ChannelProfile
from services.core.hustler.services.channel_stats import (
    BENCHMARKS_VERSION, dict_list as _dict_list, fetch_channel_live_stats,
    merge_live_stats as _merge_live_stats, refresh_external_benchmarks,
)
from services.core.hustler.infrastructure.elevenlabs_voices import fetch_elevenlabs_voices

logger = structlog.get_logger()

router = APIRouter(dependencies=[Depends(verify_token)])

__all__ = [
    "router", "ELEVENLABS_VOICES", "SHOT_SPECS", "_ensure_template", "_generate_mathematical_storyboard",
    "_persist_env_updates", "_resolve_active_encoder", "_resolve_chat_llm", "fetch_channel_live_stats",
]


def _mask_key(val: str) -> str:
    clean = val.strip()
    return f"{clean[:4]}...{clean[-4:]}" if len(clean) >= 8 else ("****" if clean else "")


def _resolve_persist_env_path() -> Path:
    raw = os.environ.get("HUSTLER_DATA_DIR", "").strip()
    return (Path(raw).resolve() / ".env") if raw else (Path(__file__).resolve().parents[5] / ".env")


def _build_system_config() -> dict[str, object]:
    gemini_key, groq_key = _resolve_env_key("GEMINI_API_KEY"), _resolve_env_key("GROQ_API_KEY")
    eleven_key, pexels_key = _resolve_env_key("ELEVENLABS_API_KEY"), _resolve_env_key("PEXELS_API_KEY")
    engine = "gemini" if gemini_key else ("groq" if groq_key else "local_deterministic")
    ffmpeg_ok, ffprobe_ok, ytdlp_ok = bool(shutil.which("ffmpeg")), bool(shutil.which("ffprobe")), bool(shutil.which("yt-dlp"))
    raw_data_dir = os.environ.get("HUSTLER_DATA_DIR", "").strip()
    data_dir_path = Path(raw_data_dir).resolve() if raw_data_dir else Path.cwd().resolve()
    return {
        "gemini_configured": bool(gemini_key), "gemini_masked": _mask_key(gemini_key),
        "groq_configured": bool(groq_key), "groq_masked": _mask_key(groq_key),
        "elevenlabs_configured": bool(eleven_key), "elevenlabs_masked": _mask_key(eleven_key),
        "pexels_configured": bool(pexels_key), "pexels_masked": _mask_key(pexels_key),
        "active_llm_engine": engine,
        "ffmpeg_available": ffmpeg_ok, "ffprobe_available": ffprobe_ok, "ytdlp_available": ytdlp_ok,
        "ffmpeg_ready": ffmpeg_ok, "ffprobe_ready": ffprobe_ok, "ytdlp_ready": ytdlp_ok,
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
    key_map = (("gemini_api_key", "GEMINI_API_KEY"), ("groq_api_key", "GROQ_API_KEY"), ("elevenlabs_api_key", "ELEVENLABS_API_KEY"), ("pexels_api_key", "PEXELS_API_KEY"))
    updates = {env_k: str(val).strip() for attr, env_k in key_map if (val := getattr(payload, attr)) is not None}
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


@router.post("/channels/tts-preview")
async def tts_preview_route(payload: TtsPreviewRequest, request: Request) -> dict[str, object]:
    return await _preview_tts_voice_impl(payload, request)


@router.get("/channels/elevenlabs/voices")
async def list_elevenlabs_voices_route(refresh: bool = False) -> dict[str, object]:
    """ElevenLabs hesabındaki canlı/klonlu sesleri getirir (anahtar yoksa yedek listeyi döner)."""
    key = _resolve_env_key("ELEVENLABS_API_KEY")
    voices = await fetch_elevenlabs_voices(key, force_refresh=refresh)
    return {"voices": voices, "configured": bool(key), "count": len(voices)}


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


async def _record_benchmarks(repo: object, channel_id: str, niche_q: str, raw_bench: object) -> None:
    bench_items = _dict_list(raw_bench)
    if not bench_items:
        return
    try:
        record_fn = getattr(repo, "record_research", None)
        if callable(record_fn):
            await record_fn(channel_id, niche_q, bench_items)
    except Exception:
        pass


_NICHE_SKIP = frozenset({
    "ve", "ile", "genel", "derinlemesine", "analiz", "rehberleri",
    "dinamikleri", "stratejik", "içerik", "kanalı", "kanal", "video", "videoları", "shorts",
})


def _pick_niche_words(chunks: list[str], limit: int = 3) -> str:
    seen: list[str] = []
    seen_low: set[str] = set()
    for ch in chunks:
        cleaned = ch.replace("&", " ").replace("/", " ").replace(",", " ").replace("|", " ")
        for tok in cleaned.split():
            w = tok.strip(".,;:!?\"'()[]{}")
            low = w.lower()
            if len(w) >= 2 and low not in _NICHE_SKIP and low not in seen_low:
                seen.append(w)
                seen_low.add(low)
                if len(seen) >= limit:
                    return " ".join(seen)
    return " ".join(seen)


def _parse_profile_dict(profile_json: str | None) -> dict[str, object]:
    if not profile_json or not profile_json.strip():
        return {}
    try:
        data = json.loads(profile_json)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _join_keyword_phrases(raw_kws: list[object], max_words: int = 4) -> str:
    chosen: list[str] = []
    seen: set[str] = set()
    total = 0
    for item in raw_kws:
        phrase = " ".join(str(item or "").strip().split())
        words = phrase.split()
        low = phrase.lower()
        if not words or low in seen:
            continue
        if not chosen and len(words) > max_words:
            return " ".join(words[:max_words])
        if total + len(words) > max_words:
            break
        seen.add(low)
        chosen.append(phrase)
        total += len(words)
        if total >= max_words:
            break
    return " ".join(chosen)


def _extract_profile_niche_hint(profile_json: str | None) -> str:
    data = _parse_profile_dict(profile_json)
    if not data:
        return ""
    raw_kws = data.get("niche_keywords")
    if isinstance(raw_kws, list):
        kw_hint = _join_keyword_phrases(list(raw_kws), max_words=4)
        if kw_hint:
            return kw_hint
    return _pick_niche_words([str(data.get("niche_label") or "")], limit=3)


def _extract_profile_relevance_text(profile_json: str | None) -> str:
    data = _parse_profile_dict(profile_json)
    if not data:
        return ""
    parts: list[str] = []
    raw_kws = data.get("niche_keywords")
    if isinstance(raw_kws, list):
        parts.extend(str(k).strip() for k in raw_kws if str(k).strip())
    for key in ("niche_label", "visual_subject_en"):
        val = str(data.get(key) or "").strip()
        if val:
            parts.append(val)
    return " ".join(parts)


def _count_external_shorts(data: dict[str, object]) -> int:
    count = 0
    for item in _dict_list(data.get("niche_benchmarks")):
        fmt = str(item.get("format") or "").lower()
        url = str(item.get("url") or "").lower()
        if (fmt == "short" or "/shorts/" in url) and (item.get("video_id") or item.get("id") or url):
            count += 1
    return count


async def _maybe_refresh_cached_benchmarks(
    repo: object, channel_id: str, channel_name: str, channel_url: str,
    cached_data: dict[str, object], cached_ts: float, niche_hint: str, relevance_text: str = "",
) -> dict[str, object]:
    raw_ver = cached_data.get("benchmarks_version")
    cached_ver = int(raw_ver) if isinstance(raw_ver, (int, float)) and not isinstance(raw_ver, bool) else 0
    if os.environ.get("PYTEST_CURRENT_TEST") or (cached_ver >= BENCHMARKS_VERSION and _count_external_shorts(cached_data) >= 3):
        return {**cached_data, "cached": True, "cached_at": cached_ts}
    query = niche_hint or str(cached_data.get("niche_query") or "").strip() or channel_name
    own = _dict_list(cached_data.get("videos")) + _dict_list(cached_data.get("shorts"))
    fresh_bench = await refresh_external_benchmarks(
        query, str(cached_data.get("channel_id") or ""), channel_name, channel_url, own, relevance_text=relevance_text
    )
    if not fresh_bench:
        return {**cached_data, "cached": True, "cached_at": cached_ts}
    updated: dict[str, object] = {
        **cached_data, "niche_query": query, "niche_benchmarks": fresh_bench, "benchmarks_version": BENCHMARKS_VERSION,
    }
    save_fn = getattr(repo, "save_live_stats_cache", None)
    saved_ts = await save_fn(channel_id, updated) if callable(save_fn) else cached_ts
    return {**updated, "cached": True, "cached_at": saved_ts}


@router.get("/channels/{channel_id}/live-stats")
async def get_channel_live_stats(channel_id: str, request: Request, refresh: bool = False) -> dict[str, object]:
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    cached_data, cached_ts = await repo.get_live_stats_cache(channel.id)
    niche_hint = _extract_profile_niche_hint(channel.profile_json)
    rel_text = _extract_profile_relevance_text(channel.profile_json)
    if not refresh and cached_data is not None:
        live_data = await _maybe_refresh_cached_benchmarks(repo, channel.id, channel.name, channel.channel_url, cached_data, cached_ts, niche_hint, rel_text)
    else:
        fresh = await (
            fetch_channel_live_stats(channel.channel_url, force_refresh=refresh, niche_hint=niche_hint)
            if niche_hint
            else fetch_channel_live_stats(channel.channel_url, force_refresh=refresh)
        )
        live_data = _merge_live_stats(cached_data, fresh, replace_benchmarks=refresh) if cached_data else dict(fresh)
        saved_ts = await repo.save_live_stats_cache(channel.id, live_data) if live_data else 0.0
        live_data = {**live_data, "cached": False, "cached_at": saved_ts}
        await _record_benchmarks(repo, channel.id, str(live_data.get("niche_query") or channel.name), live_data.get("niche_benchmarks"))
    return {
        "channel_id": channel.id, "channel_name": channel.name, "channel_url": channel.channel_url,
        "description": channel.description, "ai_summary": channel.ai_summary, "created_at": channel.created_at,
        "live_data": live_data, "sqlite_metrics": await repo.get_metrics(channel.id),
    }


@router.post("/channels/{channel_id}/refresh-inspirations")
async def refresh_channel_inspirations(channel_id: str, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    cached_data, _ = await repo.get_live_stats_cache(channel.id)
    base: dict[str, object] = dict(cached_data) if isinstance(cached_data, dict) else {}
    query = _extract_profile_niche_hint(channel.profile_json) or str(base.get("niche_query") or "").strip() or channel.name
    rel_text = _extract_profile_relevance_text(channel.profile_json)
    own = _dict_list(base.get("videos")) + _dict_list(base.get("shorts"))
    fresh_bench = await refresh_external_benchmarks(
        query, str(base.get("channel_id") or ""), channel.name, channel.channel_url, own, relevance_text=rel_text
    )
    updated: dict[str, object] = {
        **base, "niche_query": query, "niche_benchmarks": fresh_bench, "benchmarks_version": BENCHMARKS_VERSION,
    }
    saved_ts = await repo.save_live_stats_cache(channel.id, updated)
    return {"live_data": {**updated, "cached": False, "cached_at": saved_ts}, "count": len(fresh_bench)}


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


@router.post("/channels/{channel_id}/style-dna")
async def save_channel_style_dna_endpoint(channel_id: str, payload: ChannelStyleDnaRequest, request: Request) -> dict[str, object]:
    from dataclasses import asdict

    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    cur_dict = (await get_or_build_channel_profile(repo, channel, request, force_refresh=False)).to_dict()
    style_dna: dict[str, object] = {
        "subtitle_style": asdict(payload.subtitle_style), "dominant_transition": payload.dominant_transition.strip() or "cut",
        "transition_sequence": [str(t).strip() for t in payload.transition_sequence if str(t).strip()],
        "avg_cut_sec": round(max(0.5, float(payload.avg_cut_sec)), 2),
        "sfx_pattern": [str(s).strip() for s in payload.sfx_pattern if str(s).strip()],
        "pacing_label": payload.pacing_label.strip() or "Hızlı",
    }
    cur_dict["default_style_dna"] = style_dna
    updated_profile = ChannelProfile.from_dict(cur_dict)
    await repo.save_profile(channel.id, json.dumps(updated_profile.to_dict(), ensure_ascii=False))
    return {"channel_id": channel.id, "default_style_dna": style_dna}


@router.post("/channels/{channel_id}/prototypes/create-original", status_code=status.HTTP_201_CREATED)
async def create_original_short_from_prototype(channel_id: str, payload: OriginalPrototypeRequest, request: Request) -> dict[str, object]:
    from services.core.hustler.services.original_shorts_builder import create_original_shorts_template

    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    profile = await get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    return await create_original_shorts_template(repo, channel, profile, payload, llm=_resolve_chat_llm(request))


for _r in (media_router, produce_router, recipe_router, storyboard_router, render_router, automation_router):
    router.include_router(_r)
