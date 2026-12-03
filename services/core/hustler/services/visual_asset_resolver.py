"""5 katmanlı evrensel (%100 niş-bağımsız) görsel & video B-Roll çözümleyici."""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
from typing import Literal

import structlog

from services.core.hustler.api.routes.pipeline import _resolve_env_key
from services.core.hustler.services.data_card_renderer import extract_metric_callout, render_data_card_png, render_scene_card_png
from services.core.hustler.services.pexels_client import fetch_pexels_vertical_video
from services.core.hustler.services.slot_image_generator import generate_slot_image_gemini
from services.core.hustler.services.yt_broll_client import fetch_yt_broll_clips
from services.core.hustler.storage.channels import ChannelMediaAsset

logger = structlog.get_logger()

_DATA_CARD_ROLES = frozenset({"proof", "context", "twist"})
_VISUAL_TYPES = frozenset({"broll_video", "broll_image"})


def _tokenize(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]{3,}", text or "")}


def _slot_len(slot: dict[str, object]) -> float:
    try:
        st = float(str(slot.get("start_sec") or 0.0))
        en = float(str(slot.get("end_sec") or 4.0))
        return max(0.5, round(en - st, 2))
    except (TypeError, ValueError):
        return 4.0


def _slot_query(slot: dict[str, object]) -> str:
    return str(slot.get("search_query") or slot.get("prompt") or slot.get("subtitle") or slot.get("label") or "").strip()


def _pick_pool_asset(
    slot: dict[str, object],
    pool: list[ChannelMediaAsset],
    use_counts: dict[str, int],
) -> tuple[ChannelMediaAsset | None, int]:
    if not pool:
        return None, 0
    s_tokens = _tokenize(f"{slot.get('label', '')} {slot.get('subtitle', '')} {slot.get('prompt', '')}")
    best_asset: ChannelMediaAsset | None = None
    best_key: tuple[int, int] = (-999, -999)
    best_overlap = 0
    for asset in pool:
        stem = Path(asset.file_path).stem.replace("_", " ")
        a_tokens = _tokenize(f"{asset.label} {' '.join(asset.tags)} {stem}")
        overlap = len(s_tokens & a_tokens)
        key = (overlap, -use_counts.get(asset.file_path, 0))
        if key > best_key:
            best_key, best_asset, best_overlap = key, asset, overlap
    return best_asset, best_overlap


def _apply_pool_asset(
    slot: dict[str, object],
    asset: ChannelMediaAsset,
    video_cursors: dict[str, float],
    use_counts: dict[str, int],
) -> dict[str, object]:
    is_vid = asset.asset_kind == "broll_video"
    span = _slot_len(slot)
    offset = 0.0
    if is_vid and asset.duration_sec > span + 0.1:
        cursor = video_cursors.get(asset.file_path, 0.0)
        max_off = max(0.0, asset.duration_sec - span)
        offset = round(min(cursor, max_off), 2)
        nxt = round(cursor + span, 2)
        video_cursors[asset.file_path] = 0.0 if nxt > max_off else nxt
    use_counts[asset.file_path] = use_counts.get(asset.file_path, 0) + 1
    return {
        **slot,
        "media_type": "video" if is_vid else "image",
        "media_path": asset.file_path,
        "mediaOffsetSec": offset,
        "visual_source": "pool",
    }


async def _try_data_card(
    channel_id: str, slot: dict[str, object], facts: list[str], cards_used: int
) -> dict[str, object] | None:
    if cards_used >= 2:
        return None
    sub = str(slot.get("subtitle") or "")
    role = str(slot.get("beat_role") or "")
    direct = extract_metric_callout(sub, [])
    if direct is None and role not in _DATA_CARD_ROLES:
        return None
    callout = direct or extract_metric_callout(sub, facts)
    if callout is None:
        return None
    metric, headline, subline = callout
    try:
        card_path = await asyncio.to_thread(
            render_data_card_png, channel_id, str(slot.get("slot_id") or "slot"), metric, headline, subline
        )
    except Exception:
        return None
    return {**slot, "media_type": "image", "media_path": card_path, "mediaOffsetSec": 0.0, "visual_source": "data_card"}


async def _try_pexels(channel_id: str, slot: dict[str, object]) -> dict[str, object] | None:
    if not _resolve_env_key("PEXELS_API_KEY"):
        return None
    vid_path = await fetch_pexels_vertical_video(_slot_query(slot), channel_id, str(slot.get("slot_id") or "slot"))
    if not vid_path:
        return None
    return {**slot, "media_type": "video", "media_path": vid_path, "mediaOffsetSec": 0.0, "visual_source": "pexels"}


def _is_quota_error(err: str) -> bool:
    low = err.lower()
    return "429" in err or "too many requests" in low or "quota" in low or "resource_exhausted" in low


async def _try_ai_image(
    channel_id: str, slot: dict[str, object], idx: int, mode: str, ai_used: int, allow_ai: bool, state: dict[str, object]
) -> dict[str, object] | None:
    if not allow_ai or state.get("ai_quota_exhausted") or not _resolve_env_key("GEMINI_API_KEY"):
        return None
    is_hook = idx == 0 or str(slot.get("beat_role") or "") == "hook"
    if (mode == "fast" and not is_hook) or ai_used >= (1 if mode == "fast" else 4):
        return None
    prompt = _slot_query(slot)
    if not prompt:
        return None
    try:
        img_path, _model = await generate_slot_image_gemini(channel_id, str(slot.get("slot_id") or f"slot_{idx + 1}"), prompt)
    except Exception as exc:
        err_s = str(exc)
        state["ai_failed"] = True
        if _is_quota_error(err_s):
            state["ai_quota_exhausted"] = True
        logger.warning("slot_ai_image_failed", channel_id=channel_id, slot_id=slot.get("slot_id"), error=err_s)
        return None
    return {**slot, "media_type": "image", "media_path": img_path, "mediaOffsetSec": 0.0, "visual_source": "ai_image"}


async def _try_scene_card(channel_id: str, slot: dict[str, object], idx: int) -> dict[str, object] | None:
    headline = str(slot.get("subtitle") or slot.get("label") or f"Sahne {idx + 1}").strip()
    raw_sub = str(slot.get("directive") or slot.get("label") or "").strip()
    subline = "" if raw_sub == headline else raw_sub
    role = str(slot.get("beat_role") or ("hook" if idx == 0 else "context")).strip()
    try:
        card_path = await asyncio.to_thread(
            render_scene_card_png, channel_id, str(slot.get("slot_id") or f"slot_{idx + 1}"), role, headline, subline, idx + 1
        )
    except Exception as exc:
        logger.warning("scene_card_fallback_failed", channel_id=channel_id, slot_id=slot.get("slot_id"), error=str(exc))
        return None
    return {**slot, "media_type": "image", "media_path": card_path, "mediaOffsetSec": 0.0, "visual_source": "data_card"}


async def _resolve_primary_slot(
    channel_id: str, slot: dict[str, object], idx: int, pool: list[ChannelMediaAsset],
    facts: list[str], mode: str, allow_ai: bool, state: dict[str, object],
) -> dict[str, object]:
    video_cursors, use_counts, prev_sources = state["cursors"], state["uses"], state["prev"]
    assert isinstance(video_cursors, dict) and isinstance(use_counts, dict) and isinstance(prev_sources, list)
    cards_used, ai_used = int(str(state["cards"])), int(str(state["ai"]))
    avoid_pool = len(prev_sources) >= 2 and prev_sources[-1] == "pool" and prev_sources[-2] == "pool"
    asset, overlap = _pick_pool_asset(slot, pool, use_counts)

    if not avoid_pool and overlap > 0 and asset is not None:
        return _apply_pool_asset(slot, asset, video_cursors, use_counts)
    card_slot = await _try_data_card(channel_id, slot, facts, cards_used)
    if card_slot is not None:
        state["cards"] = cards_used + 1
        return card_slot
    pexels_slot = await _try_pexels(channel_id, slot)
    if pexels_slot is not None:
        return pexels_slot
    ai_slot = await _try_ai_image(channel_id, slot, idx, mode, ai_used, allow_ai, state)
    if ai_slot is not None:
        state["ai"] = ai_used + 1
        return ai_slot
    if asset is not None:
        return _apply_pool_asset(slot, asset, video_cursors, use_counts)
    return slot


async def _fill_pending_with_broll_or_cards(
    channel_id: str, out: list[dict[str, object]], pending: list[int], summary: dict[str, int], topic_hint: str = "",
) -> bool:
    queries = [(i, _slot_query(out[i]), _slot_len(out[i])) for i in pending]
    broll_map = await fetch_yt_broll_clips(channel_id, queries, max_videos=3, topic_hint=topic_hint)
    used_scene_card = False
    for idx in pending:
        clip = broll_map.get(idx)
        if clip is not None:
            clip_path, offset_sec = clip
            out[idx] = {
                **out[idx], "media_type": "video", "media_path": clip_path,
                "mediaOffsetSec": offset_sec, "visual_source": "stock", "keepTemplateAudio": False,
            }
            summary["stock"] += 1
            continue
        sc_slot = await _try_scene_card(channel_id, out[idx], idx)
        if sc_slot is not None:
            out[idx] = sc_slot
            summary["data_card"] += 1
        used_scene_card = True
    return used_scene_card


def _is_fallback_scene_card(slot: dict[str, object]) -> bool:
    return str(slot.get("visual_source") or "") == "data_card" and "scene_card_" in str(slot.get("media_path") or "")


def _prepare_slot(slot: dict[str, object], replace_fallback_cards: bool) -> dict[str, object]:
    if replace_fallback_cards and _is_fallback_scene_card(slot):
        return {**slot, "media_path": "", "visual_source": ""}
    return slot


async def resolve_slots_visuals(
    channel_id: str,
    slots: list[dict[str, object]],
    assets: list[ChannelMediaAsset],
    *,
    facts: list[str] | None = None,
    mode: Literal["balanced", "fast", "deep"] = "balanced",
    allow_ai_images: bool = True,
    warnings_out: list[str] | None = None,
    allow_scene_card_fallback: bool = True,
    replace_fallback_cards: bool = False,
    topic_hint: str = "",
) -> tuple[list[dict[str, object]], dict[str, int]]:
    """5 katmanlı evrensel öncelik zinciriyle (Havuz -> Veri Kartı -> Pexels -> AI -> YT B-Roll -> Sahne Kartı) doldurur."""
    pool = [a for a in assets if a.asset_kind in _VISUAL_TYPES and a.file_path.strip()]
    summary: dict[str, int] = {"pool": 0, "data_card": 0, "pexels": 0, "ai_image": 0, "stock": 0}
    state: dict[str, object] = {"cursors": {}, "uses": {}, "prev": [], "cards": 0, "ai": 0, "ai_failed": False, "ai_quota_exhausted": False}
    prev_list = state["prev"]
    assert isinstance(prev_list, list)

    out: list[dict[str, object]] = []
    pending: list[int] = []
    for idx, raw_slot in enumerate(slots):
        slot = _prepare_slot(raw_slot, replace_fallback_cards)
        if str(slot.get("media_path") or "").strip():
            out.append(slot)
            src = str(slot.get("visual_source") or "")
            summary[src] = summary.get(src, 0) + (1 if src in summary else 0)
            prev_list.append(src)
            continue
        resolved = await _resolve_primary_slot(channel_id, slot, idx, pool, facts or [], mode, allow_ai_images, state)
        out.append(resolved)
        src = str(resolved.get("visual_source") or "")
        if src in summary:
            summary[src] += 1
        elif allow_scene_card_fallback:
            pending.append(idx)
        prev_list.append(src)

    used_scene_card = False
    if pending:
        used_scene_card = await _fill_pending_with_broll_or_cards(channel_id, out, pending, summary, topic_hint=topic_hint)
    if warnings_out is not None and state.get("ai_failed") and used_scene_card:
        msg = "AI görsel kotası dolduğu için yedek sahne kartı kullanıldı."
        if msg not in warnings_out:
            warnings_out.append(msg)
    return out, summary
