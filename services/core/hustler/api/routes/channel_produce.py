from __future__ import annotations

import asyncio
from dataclasses import field
import json
from pathlib import Path
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field
from pydantic.dataclasses import dataclass

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_media import ensure_template
from services.core.hustler.api.routes.channel_render import _ensure_job_repo
from services.core.hustler.api.routes.channel_schemas import PublishPackRequest, ReplaceSlotMediaRequest, get_channel_repo
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.services.autonomous_producer import (
    ProduceSpec,
    create_initial_produce_template,
    run_autonomous_produce,
)
from services.core.hustler.services.publish_pack import generate_publish_pack
from services.core.hustler.services.spec_patcher import apply_chat_edit_patch
from services.core.hustler.services.studio_director import run_studio_director_chat
from services.core.hustler.services.visual_asset_resolver import resolve_slots_visuals
from services.core.hustler.services.yt_broll_client import extract_yt_broll_ids, fetch_single_yt_broll_clip
from services.core.hustler.storage.jobs import JobStatus

router = APIRouter(dependencies=[Depends(verify_token)])


@dataclass
class ProduceRequest:
    prompt: Annotated[str, Field(min_length=2)]
    template_id: Optional[str] = None
    duration_sec: float = 0.0
    mode: Literal["balanced", "fast", "deep"] = "balanced"
    voice_id: Optional[str] = None
    generate_audio: bool = True


@dataclass
class AutoFillMediaRequest:
    mode: Literal["balanced", "fast", "deep"] = "balanced"
    allow_ai_images: bool = True


@dataclass
class ChatEditRequest:
    instruction: Annotated[str, Field(min_length=2)]
    mode: Literal["balanced", "fast", "deep"] = "balanced"


@dataclass
class ChatHistoryTurn:
    role: Literal["user", "director"]
    text: str


@dataclass
class StudioChatRequest:
    message: Annotated[str, Field(min_length=1)]
    surface: Literal["hub", "canvas"] = "hub"
    template_id: Optional[str] = None
    mode: Literal["balanced", "fast", "deep"] = "balanced"
    history: list[ChatHistoryTurn] = field(default_factory=list)


@router.post("/channels/{channel_id}/produce")
async def start_autonomous_produce(
    channel_id: str,
    payload: ProduceRequest,
    request: Request,
) -> dict[str, object]:
    """Tek cümlelik prompttan 5 adımlı otonom Shorts üretim işini başlatır."""
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")

    templates = await repo.list_templates(channel_id)
    spec = ProduceSpec(
        channel_id=channel_id,
        prompt=payload.prompt.strip(),
        template_id=payload.template_id,
        duration_sec=payload.duration_sec,
        mode=payload.mode,
        voice_id=payload.voice_id,
        generate_audio=payload.generate_audio,
    )
    tpl, recipe = await create_initial_produce_template(repo, channel, templates, spec)

    job_repo = await _ensure_job_repo(request)
    job_id = await job_repo.create()
    await job_repo.update(job_id, JobStatus.GENERATING, progress_pct=5, current_step="1/5 • Brief & Reçete", output_path=tpl.id)

    broker_obj = getattr(request.app.state, "event_broker", None)
    broker = broker_obj if isinstance(broker_obj, EventBroker) else None
    running_jobs = getattr(request.app.state, "running_jobs", None)
    if not isinstance(running_jobs, dict):
        running_jobs = {}
        request.app.state.running_jobs = running_jobs

    task = asyncio.create_task(
        run_autonomous_produce(job_id, tpl, recipe, channel, spec, repo, job_repo, request, broker=broker, running_jobs=running_jobs)
    )
    running_jobs[job_id] = task
    return {"job_id": job_id, "status": "GENERATING", "progress_pct": 5, "template": tpl.to_dict()}


@router.get("/channels/{channel_id}/produce/{job_id}")
async def get_autonomous_produce_status(
    channel_id: str,
    job_id: str,
    request: Request,
) -> dict[str, object]:
    """Devam eden veya biten otonom üretim işinin güncel durumu ile şablonunu döndürür."""
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")

    job_repo = await _ensure_job_repo(request)
    job = await job_repo.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Üretim işi bulunamadı: {job_id}")

    tpl = await repo.get_template(channel_id, job.output_path) if job.output_path else None
    return {
        "job": {
            "job_id": job.job_id,
            "status": job.status.value,
            "progress_pct": job.progress_pct,
            "current_step": job.current_step,
            "error_message": job.error_message,
            "template_id": job.output_path,
        },
        "template": tpl.to_dict() if tpl else None,
    }


@router.post("/channels/{channel_id}/templates/{template_id}/auto-fill-media")
async def auto_fill_template_media(
    channel_id: str,
    template_id: str,
    payload: AutoFillMediaRequest,
    request: Request,
) -> dict[str, object]:
    """Taslak sahnelerdeki boş görselleri 4 katmanlı evrensel çözümleyiciyle otomatik doldurur."""
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    tpl = await ensure_template(repo, channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Şablon bulunamadı: {template_id}")

    assets = await repo.list_media_assets(channel_id)
    dna = dict(tpl.template_dna or {})
    research_raw = dna.get("research")
    raw_facts = research_raw.get("facts") if isinstance(research_raw, dict) else None
    facts = [str(f).strip() for f in raw_facts if str(f).strip()] if isinstance(raw_facts, list) else []

    resolved_slots, visual_summary = await resolve_slots_visuals(
        channel_id,
        tpl.slots,
        assets,
        facts=facts,
        mode=payload.mode,
        allow_ai_images=payload.allow_ai_images,
        replace_fallback_cards=True,
        topic_hint=tpl.title,
    )
    dna["visual_summary"] = visual_summary
    updated = await repo.update_template(channel_id, template_id, slots=resolved_slots, template_dna=dna)
    return {"template": (updated or tpl).to_dict(), "visual_summary": visual_summary}


def _recompute_visual_summary(slots: list[dict[str, object]]) -> dict[str, int]:
    summary: dict[str, int] = {"pool": 0, "data_card": 0, "pexels": 0, "ai_image": 0, "stock": 0}
    for sl in slots:
        src = str(sl.get("visual_source") or "").strip()
        if src in summary and str(sl.get("media_path") or "").strip():
            summary[src] += 1
    return summary


def _slot_dur_sec(slot: dict[str, object]) -> float:
    try:
        return max(1.0, float(str(slot.get("end_sec") or 4.0)) - float(str(slot.get("start_sec") or 0.0)))
    except (TypeError, ValueError):
        return 4.0


@router.post("/channels/{channel_id}/templates/{template_id}/slots/{slot_index}/replace-media")
async def replace_slot_media(
    channel_id: str,
    template_id: str,
    slot_index: int,
    payload: ReplaceSlotMediaRequest,
    request: Request,
) -> dict[str, object]:
    """Tek bir sahnenin B-Roll videosunu mevcut sahnelerdeki kimlikleri dışlayarak yeniler."""
    repo = get_channel_repo(request)
    if await repo.get_by_id(channel_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    tpl = await ensure_template(repo, channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Şablon bulunamadı: {template_id}")
    if slot_index < 0 or slot_index >= len(tpl.slots):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Geçersiz sahne indeksi: {slot_index}")

    slots = [dict(s) for s in tpl.slots]
    target = slots[slot_index]
    user_query = payload.query.strip()
    query_text = user_query or str(target.get("search_query") or target.get("prompt") or target.get("subtitle") or target.get("label") or "").strip()
    exclude_ids = extract_yt_broll_ids(slots)
    clip = await fetch_single_yt_broll_clip(
        channel_id, slot_index, query_text, _slot_dur_sec(target), topic_hint=tpl.title, exclude_ids=exclude_ids
    )
    if clip is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Bu sahne için yeni B-Roll klibi bulunamadı; mevcut sahne korundu.",
        )

    clip_path, offset_sec = clip
    next_slot: dict[str, object] = {
        **target,
        "media_type": "video",
        "media_path": clip_path,
        "mediaOffsetSec": offset_sec,
        "visual_source": "stock",
        "keepTemplateAudio": False,
    }
    if user_query:
        next_slot["prompt"] = user_query
    slots[slot_index] = next_slot

    dna = dict(tpl.template_dna or {})
    dna["visual_summary"] = _recompute_visual_summary(slots)
    updated = await repo.update_template(channel_id, template_id, slots=slots, template_dna=dna)
    return {"template": (updated or tpl).to_dict(), "slot_index": slot_index}


def _valid_cached_publish_pack(dna: dict[str, object]) -> dict[str, object] | None:
    raw = dna.get("publish_pack")
    if not isinstance(raw, dict):
        return None
    titles, desc = raw.get("titles"), raw.get("description")
    if not isinstance(titles, list) or not titles or not isinstance(desc, str) or not desc.strip():
        return None
    cover = str(raw.get("cover_path") or "").strip()
    if cover and not Path(cover).is_file():
        return None
    return dict(raw)


@router.post("/channels/{channel_id}/templates/{template_id}/publish-pack")
async def create_or_get_publish_pack(
    channel_id: str,
    template_id: str,
    payload: PublishPackRequest,
    request: Request,
) -> dict[str, object]:
    """Render sonrası YouTube Shorts yayın paketini üretir veya SQLite önbelleğinden döndürür."""
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    tpl = await ensure_template(repo, channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Şablon bulunamadı: {template_id}")

    dna = dict(tpl.template_dna or {})
    if not payload.force_refresh:
        cached = _valid_cached_publish_pack(dna)
        if cached is not None:
            return {"publish_pack": cached, "cached": True, "template": tpl.to_dict()}

    pack = await generate_publish_pack(channel, tpl, request)
    dna["publish_pack"] = pack
    updated = await repo.update_template(channel_id, template_id, template_dna=dna)
    return {"publish_pack": pack, "cached": False, "template": (updated or tpl).to_dict()}


def _channel_niche_label(profile_json: str, fallback: str) -> str:
    if profile_json:
        try:
            data = json.loads(profile_json)
            if isinstance(data, dict) and str(data.get("niche_label") or "").strip():
                return str(data["niche_label"]).strip()
        except Exception:
            pass
    return fallback


@router.post("/channels/{channel_id}/templates/{template_id}/chat-edit")
async def chat_edit_template(
    channel_id: str,
    template_id: str,
    payload: ChatEditRequest,
    request: Request,
) -> dict[str, object]:
    """Sohbetten gelen komutla yalnızca hedeflenen sahne veya stili cerrahi olarak yamalar."""
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    tpl = await ensure_template(repo, channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Şablon bulunamadı: {template_id}")

    niche_label = _channel_niche_label(channel.profile_json or "", channel.name)
    patch, changes, touched_slots = await apply_chat_edit_patch(tpl, payload.instruction.strip(), payload.mode, niche_label, request)
    raw_slots = patch.get("slots")
    raw_cues = patch.get("subtitle_cues")
    raw_style = patch.get("subtitle_style")
    raw_dna = patch.get("template_dna")
    updated = await repo.update_template(
        channel_id,
        template_id,
        slots=[dict(s) for s in raw_slots if isinstance(s, dict)] if isinstance(raw_slots, list) else None,
        narration_script=str(patch.get("narration_script") or tpl.narration_script),
        subtitle_cues=[dict(c) for c in raw_cues if isinstance(c, dict)] if isinstance(raw_cues, list) else None,
        subtitle_style=dict(raw_style) if isinstance(raw_style, dict) else None,
        template_dna=dict(raw_dna) if isinstance(raw_dna, dict) else None,
    )
    return {
        "template": (updated or tpl).to_dict(),
        "changes": changes,
        "touched_slots": touched_slots,
        "critic": patch.get("critic"),
    }


@router.post("/channels/{channel_id}/studio-chat")
async def studio_director_chat(
    channel_id: str,
    payload: StudioChatRequest,
    request: Request,
) -> dict[str, object]:
    """Ekran 1 ve Ekran 2 serbest mesajlarını doğrudan LLM AI Yönetmen'e yönlendirir."""
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")

    tpl = None
    if payload.template_id:
        tpl = await ensure_template(repo, channel_id, payload.template_id)
        if tpl is None and payload.surface == "canvas":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Şablon bulunamadı: {payload.template_id}")

    cached_live_stats, _ = await repo.get_live_stats_cache(channel_id)
    history = [{"role": t.role, "text": t.text} for t in payload.history[-8:]]
    return await run_studio_director_chat(
        repo=repo,
        channel=channel,
        template=tpl,
        message=payload.message.strip(),
        surface=payload.surface,
        history=history,
        mode=payload.mode,
        request=request,
        cached_live_stats=cached_live_stats,
    )
