"""Artımlı (delta) arka plan kanal ve Global v4 benchmark senkronizasyon servisi."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import time

from fastapi import FastAPI
import structlog
import yt_dlp

from services.core.hustler.api.routes.channels import _count_external_shorts, _extract_profile_niche_hint, _extract_profile_relevance_text
from services.core.hustler.db import Database
from services.core.hustler.discovery.external_prototypes import extract_handle_slug
from services.core.hustler.discovery.peer_shorts import BENCHMARKS_VERSION
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.services.channel_analytics import compute_channel_analytics
from services.core.hustler.services.channel_stats import (
    _clean_channel_name, _fetch_main_channel_meta_sync, dict_list, format_count, merge_live_stats, refresh_external_benchmarks,
)
from services.core.hustler.services.channel_video_enricher import (
    _enrich_missing_dates, _format_days_ago_text, _get_channel_tab_time_map, _get_channel_tab_time_map_and_totals, _resolve_entry_publish_info,
)
from services.core.hustler.storage.channels import Channel, ChannelRepository

logger = structlog.get_logger()
_DELTA_OPTS: dict[str, object] = {"extract_flat": True, "playlist_items": "1:15", "quiet": True, "skip_download": True, "no_warnings": True, "socket_timeout": 8}


def _to_int(val: object) -> int:
    if isinstance(val, bool):
        return 0
    return int(val) if isinstance(val, (int, float)) else (int(val.strip()) if isinstance(val, str) and val.strip().isdigit() else 0)


def _safe_benchmarks_ver(data: dict[str, object] | None) -> int:
    raw = data.get("benchmarks_version") if isinstance(data, dict) else None
    return int(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else 0


def _ensure_channel_repo(app: FastAPI) -> ChannelRepository:
    if isinstance(existing := getattr(app.state, "channel_repo", None), ChannelRepository):
        return existing
    if not isinstance(db := getattr(app.state, "db", None), Database):
        raise RuntimeError("Database is not initialized in app.state")
    repo = ChannelRepository(db)
    app.state.channel_repo = repo
    return repo


def _build_delta_item(
    entry: dict[str, object], vid: str, item_type: str, time_map: dict[str, str], now_ts: float,
) -> dict[str, object]:
    t_text = time_map.get(vid)
    days_ago, publish_date = _resolve_entry_publish_info(entry, t_text, now_ts)
    default_text, time_period = _format_days_ago_text(days_ago)
    url_prefix = "shorts/" if item_type == "short" else "watch?v="
    ch_name = str(entry.get("channel") or entry.get("uploader") or entry.get("uploader_id") or "").strip() or None
    return {
        "id": vid, "type": item_type, "title": entry.get("title"), "url": f"https://www.youtube.com/{url_prefix}{vid}",
        "view_count": entry.get("view_count"), "duration": entry.get("duration"), "channel_name": ch_name,
        "published_text": t_text or default_text, "publish_date": publish_date, "days_ago": days_ago, "time_period": time_period,
    }


def _extract_recent_tab_delta(
    tab_url: str, item_type: str, time_map: dict[str, str], known_ids: set[str],
) -> tuple[list[dict[str, object]], int]:
    new_items: list[dict[str, object]] = []
    updated_known: list[dict[str, object]] = []
    now_ts = time.time()
    try:
        with yt_dlp.YoutubeDL(_DELTA_OPTS) as ydl:
            info = ydl.extract_info(tab_url, download=False) or {}
            for entry in info.get("entries", []) or []:
                if not isinstance(entry, dict) or not entry.get("title"):
                    continue
                vid = str(entry.get("id") or "").strip()
                if not vid:
                    continue
                if vid in known_ids:
                    patch: dict[str, object] = {"id": vid}
                    if entry.get("view_count") is not None:
                        patch["view_count"] = entry.get("view_count")
                    updated_known.append(patch)
                else:
                    new_items.append(_build_delta_item(entry, vid, item_type, time_map, now_ts))
    except Exception as err:
        logger.warning("channel_sync_tab_delta_failed", url=tab_url, error=str(err))
    if new_items:
        _enrich_missing_dates(new_items, now_ts)
    return new_items + updated_known, len(new_items)


def _fetch_recent_channel_delta_sync(
    channel_url: str, known_video_ids: set[str], known_short_ids: set[str],
) -> tuple[dict[str, object], int, int]:
    base_url = channel_url.strip().rstrip("/")
    if not base_url.startswith("http"):
        base_url = f"https://www.youtube.com/{base_url}"

    def _vid_delta() -> tuple[dict[str, int | None], list[dict[str, object]], int]:
        v_map, totals = _get_channel_tab_time_map_and_totals(f"{base_url}/videos")
        return totals, *_extract_recent_tab_delta(f"{base_url}/videos", "video", v_map, known_video_ids)

    def _short_delta() -> tuple[list[dict[str, object]], int]:
        return _extract_recent_tab_delta(f"{base_url}/shorts", "short", _get_channel_tab_time_map(f"{base_url}/shorts"), known_short_ids)

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_main, f_vid, f_short = pool.submit(_fetch_main_channel_meta_sync, base_url, channel_url), pool.submit(_vid_delta), pool.submit(_short_delta)
        avatar_url, subscribers, channel_name, description, channel_id = f_main.result()
        totals, videos_delta, new_v_cnt = f_vid.result()
        shorts_delta, new_s_cnt = f_short.result()

    resolved_name = channel_name or _clean_channel_name({}, base_url) or extract_handle_slug(base_url)
    payload: dict[str, object] = {
        "channel_name": resolved_name, "channel_id": channel_id, "channel_url": channel_url, "avatar_url": avatar_url,
        "description": description, "subscribers": subscribers, "subscribers_formatted": format_count(subscribers) if subscribers is not None else None,
        "videos": videos_delta, "shorts": shorts_delta, "fetched_at": time.time(), "is_live": True,
    }
    if totals.get("total_videos"):
        payload["channel_total_videos"], payload["channel_total_videos_formatted"] = totals["total_videos"], format_count(totals["total_videos"])
    if totals.get("total_views"):
        payload["channel_total_views"], payload["channel_total_views_formatted"] = totals["total_views"], format_count(totals["total_views"])
    return payload, new_v_cnt, new_s_cnt


def _bench_key(item: dict[str, object]) -> str:
    return str(item.get("video_id") or item.get("id") or "").strip()


def _bench_rank_key(item: dict[str, object]) -> tuple[int, int]:
    return (_to_int(item.get("view_count")), _to_int(item.get("like_count")))


def _merge_v4_benchmarks(old_data: dict[str, object], fresh_bench: list[dict[str, object]]) -> list[dict[str, object]]:
    if _safe_benchmarks_ver(old_data) < BENCHMARKS_VERSION or _count_external_shorts(old_data) < 3:
        return fresh_bench if fresh_bench else dict_list(old_data.get("niche_benchmarks"))
    by_id: dict[str, dict[str, object]] = {k: it for it in dict_list(old_data.get("niche_benchmarks")) if (k := _bench_key(it))}
    for item in fresh_bench:
        if (k := _bench_key(item)):
            by_id[k] = {**by_id.get(k, {}), **item}
    shorts = [it for it in by_id.values() if str(it.get("format") or "").lower() == "short" or "/shorts/" in str(it.get("url") or "").lower()]
    short_keys = {_bench_key(it) for it in shorts}
    longs = [it for it in by_id.values() if _bench_key(it) not in short_keys]
    shorts.sort(key=_bench_rank_key, reverse=True)
    longs.sort(key=_bench_rank_key, reverse=True)
    return shorts[:10] + longs[:6]


async def sync_channel_incremental(app: FastAPI, channel: Channel) -> dict[str, object] | None:
    """Kanalın yeni videolarını delta olarak ve Global v4 benchmark'larını artımlı eşitler."""
    repo = _ensure_channel_repo(app)
    cached_data, _ = await repo.get_live_stats_cache(channel.id)
    base: dict[str, object] = dict(cached_data) if isinstance(cached_data, dict) else {}
    known_v = {str(it.get("id")) for it in dict_list(base.get("videos")) if it.get("id")}
    known_s = {str(it.get("id")) for it in dict_list(base.get("shorts")) if it.get("id")}

    delta, new_v_cnt, new_s_cnt = await asyncio.to_thread(_fetch_recent_channel_delta_sync, channel.channel_url, known_v, known_s)
    merged = merge_live_stats(base, delta)
    all_v, all_s = dict_list(merged.get("videos")), dict_list(merged.get("shorts"))
    merged["analytics"] = compute_channel_analytics(all_v, all_s)

    niche_hint = _extract_profile_niche_hint(channel.profile_json) or str(merged.get("niche_query") or "").strip() or channel.name
    fresh_bench = await refresh_external_benchmarks(
        niche_hint, str(merged.get("channel_id") or ""), channel.name, channel.channel_url,
        all_v + all_s, relevance_text=_extract_profile_relevance_text(channel.profile_json),
    )
    benchmarks = _merge_v4_benchmarks(base, fresh_bench)
    merged.update({"niche_query": niche_hint, "niche_benchmarks": benchmarks, "benchmarks_version": BENCHMARKS_VERSION})
    saved_ts = await repo.save_live_stats_cache(channel.id, merged)

    broker = getattr(app.state, "event_broker", None)
    if isinstance(broker, EventBroker):
        broker.broadcast("channel.live_stats_updated", {"channel_id": channel.id, "channel_name": channel.name, "new_videos": new_v_cnt, "new_shorts": new_s_cnt, "benchmarks_count": len(benchmarks), "synced_at": saved_ts})
    return {**merged, "cached": False, "cached_at": saved_ts}


def _is_channel_due(cached: dict[str, object] | None, cached_ts: float, interval_sec: int, now_ts: float) -> bool:
    return cached is None or _safe_benchmarks_ver(cached) < BENCHMARKS_VERSION or (now_ts - cached_ts) >= interval_sec


async def _pick_oldest_due_channel(repo: ChannelRepository, interval_sec: int, now_ts: float) -> Channel | None:
    oldest: tuple[float, Channel] | None = None
    for ch in await repo.list_all():
        cached, cached_ts = await repo.get_live_stats_cache(ch.id)
        if _is_channel_due(cached, cached_ts, interval_sec, now_ts) and (oldest is None or cached_ts < oldest[0]):
            oldest = (cached_ts, ch)
    return oldest[1] if oldest else None


async def _sync_safe(app: FastAPI, ch: Channel) -> None:
    try:
        await sync_channel_incremental(app, ch)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.warning("channel_sync_failed", channel_id=ch.id, error=str(exc))


async def channel_sync_loop(app: FastAPI, tick_sec: int = 180, channel_interval_sec: int = 1200) -> None:
    """Açılış geçişinden sonra her döngüde en eski süresi dolmuş tek kanalı artımlı yeniler."""
    try:
        await asyncio.sleep(5)
        repo = _ensure_channel_repo(app)
        for ch in await repo.list_all():
            cached, cached_ts = await repo.get_live_stats_cache(ch.id)
            if _is_channel_due(cached, cached_ts, channel_interval_sec, time.time()):
                await _sync_safe(app, ch)
                await asyncio.sleep(4)
        while True:
            await asyncio.sleep(max(10, int(tick_sec)))
            if (due := await _pick_oldest_due_channel(repo, channel_interval_sec, time.time())) is not None:
                await _sync_safe(app, due)
    except asyncio.CancelledError:
        return
