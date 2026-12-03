"""Kanal otomasyonu API uçları (Aşama 25.3)."""

from __future__ import annotations

from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field
from pydantic.dataclasses import dataclass

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_schemas import get_channel_repo
from services.core.hustler.services.channel_automation import (
    get_automation_repo,
    trigger_channel_automation,
)
from services.core.hustler.storage.channel_automations import ChannelAutomation

router = APIRouter(dependencies=[Depends(verify_token)])


@dataclass
class ChannelAutomationUpdateRequest:
    enabled: bool = False
    brief_prompt: str = ""
    cadence: Literal["daily", "weekly", "interval_hours"] = "daily"
    run_hour: Annotated[int, Field(ge=0, le=23)] = 9
    run_minute: Annotated[int, Field(ge=0, le=59)] = 0
    interval_hours: Annotated[int, Field(ge=1, le=168)] = 24
    template_id: Optional[str] = None
    duration_sec: Annotated[float, Field(ge=0.0, le=180.0)] = 35.0
    mode: Literal["balanced", "fast", "deep"] = "balanced"
    generate_audio: bool = True


async def _require_channel_name(request: Request, channel_id: str) -> str:
    channel = await get_channel_repo(request).get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    return channel.name


@router.get("/channels/{channel_id}/automation")
async def get_channel_automation(channel_id: str, request: Request) -> dict[str, object]:
    """Kanalın periyodik otomasyon kuralını döndürür."""
    await _require_channel_name(request, channel_id)
    auto_repo = get_automation_repo(request.app)
    await auto_repo.init_table()
    rule = await auto_repo.get(channel_id)
    return {"automation": (rule or ChannelAutomation(channel_id=channel_id)).to_dict()}


@router.put("/channels/{channel_id}/automation")
async def put_channel_automation(
    channel_id: str,
    payload: ChannelAutomationUpdateRequest,
    request: Request,
) -> dict[str, object]:
    """Kanal otomasyon kuralını oluşturur veya günceller."""
    await _require_channel_name(request, channel_id)
    auto_repo = get_automation_repo(request.app)
    await auto_repo.init_table()
    saved = await auto_repo.upsert(
        channel_id,
        enabled=payload.enabled,
        brief_prompt=payload.brief_prompt,
        cadence=payload.cadence,
        run_hour=payload.run_hour,
        run_minute=payload.run_minute,
        interval_hours=payload.interval_hours,
        template_id=payload.template_id,
        duration_sec=payload.duration_sec,
        mode=payload.mode,
        generate_audio=payload.generate_audio,
    )
    return {"automation": saved.to_dict()}


@router.post("/channels/{channel_id}/automation/run-now")
async def run_channel_automation_now(channel_id: str, request: Request) -> dict[str, object]:
    """Kanalın otomasyon brief'ini hemen tetikler ve taslağı üretir."""
    channel_name = await _require_channel_name(request, channel_id)
    auto_repo = get_automation_repo(request.app)
    await auto_repo.init_table()
    rule = await auto_repo.get(channel_id) or ChannelAutomation(
        channel_id=channel_id,
        enabled=False,
        brief_prompt=f"{channel_name} için güncel Shorts taslağı",
    )
    return await trigger_channel_automation(request.app, rule)


@router.post("/channels/{channel_id}/automation/ack")
async def ack_channel_automation(channel_id: str, request: Request) -> dict[str, object]:
    """Kanalın okunmamış otomatik taslak sayacını sıfırlar."""
    await _require_channel_name(request, channel_id)
    auto_repo = get_automation_repo(request.app)
    await auto_repo.init_table()
    updated = await auto_repo.ack_unread(channel_id)
    return {"automation": (updated or ChannelAutomation(channel_id=channel_id)).to_dict()}
