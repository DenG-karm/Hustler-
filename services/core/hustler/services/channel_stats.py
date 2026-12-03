from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import re
import time

import structlog
import yt_dlp

from services.core.hustler.discovery.external_prototypes import (
    enrich_and_filter_external_prototypes,
    extract_handle_slug as _extract_handle_slug,
    is_same_channel as _is_same_channel,
)
from services.core.hustler.discovery.peer_shorts import (
    BENCHMARKS_VERSION,
    discover_peer_benchmarks,
    merge_diversified_shorts,
    translate_niche_to_global_en,
)
from services.core.hustler.discovery.service import _search_youtube_shorts_sync, _search_youtube_ytdlp_sync
from services.core.hustler.services.channel_analytics import compute_channel_analytics
from services.core.hustler.services.channel_video_enricher import (
    _PUBLISH_DATE_CACHE, _enrich_missing_dates, _extract_channel_totals_from_initial_data,
    _fetch_video_publish_date_sync, _format_days_ago_text, _get_channel_tab_time_map,
    _get_channel_tab_time_map_and_totals, _parse_time_text_to_days, _resolve_entry_days_ago, _resolve_entry_publish_info,
)

__all__ = [
    "BENCHMARKS_VERSION", "CACHE_TTL_SECONDS", "fetch_channel_live_stats", "format_count", "infer_channel_niche_query",
    "refresh_external_benchmarks", "_PUBLISH_DATE_CACHE", "_enrich_missing_dates",
    "_extract_channel_totals_from_initial_data", "_extract_handle_slug", "_fetch_video_publish_date_sync",
    "_format_days_ago_text", "_get_channel_tab_time_map", "_get_channel_tab_time_map_and_totals",
    "_is_same_channel", "_parse_time_text_to_days", "_resolve_entry_days_ago", "_resolve_entry_publish_info",
]

logger = structlog.get_logger()

_STOPWORDS: set[str] = {
    "ve", "ile", "bir", "bu", "da", "de", "için", "nasıl", "neden", "ne", "olan",
    "daha", "çok", "en", "mi", "mı", "mu", "mü", "gibi", "kadar", "sonra", "önce",
    "ama", "fakat", "veya", "ya", "ki", "her", "hiç", "var", "yok", "shorts", "short",
    "video", "youtube", "official", "resmi", "kanal", "kanalı", "the", "and", "for",
    "with", "that", "this", "from", "what", "how", "why", "who", "are", "was", "were",
    "world", "biggest", "tried", "every", "week", "join", "new", "your", "you", "best",
    "most", "all", "watch", "episode", "full", "part", "subscribe", "channel", "videos",
    "trying", "making", "really", "actually", "ever",
}

_STATS_CACHE: dict[str, tuple[float, dict[str, object]]] = {}
_INFLIGHT_STATS: dict[tuple[int, str], asyncio.Task[dict[str, object]]] = {}
CACHE_TTL_SECONDS = 1800.0


def _brand_exclude_tokens(channel_name: str, channel_url: str = "") -> set[str]:
    exclude: set[str] = set()
    handle = _extract_handle_slug(channel_url).lstrip("@") if channel_url else ""
    for src in (channel_name, handle):
        for tok in re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]{3,}", src.lower()):
            exclude.add(tok)
        joined = re.sub(r"[^a-zA-ZçğıöşüÇĞİÖŞÜ0-9]", "", src.lower())
        if len(joined) >= 3:
            exclude.add(joined)
    return exclude


def infer_channel_niche_query(
    channel_name: str,
    description: str,
    videos: list[dict[str, object]],
    shorts: list[dict[str, object]],
    channel_url: str = "",
) -> str:
    """Kanalın gerçek video/Shorts başlıklarından ve açıklamasından marka dışı niş arama sorgusunu çıkarır."""
    combined = sorted(videos + shorts, key=lambda x: int(str(x.get("view_count") or 0)), reverse=True)
    corpus = [str(it.get("title") or "").strip() for it in combined[:15] if str(it.get("title") or "").strip()]
    if description:
        corpus.append(description[:200])

    exclude = _brand_exclude_tokens(channel_name, channel_url)
    words = [
        tok
        for text in corpus
        for tok in re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]{3,}", text.lower())
        if tok not in _STOPWORDS and tok not in exclude and not tok.isdigit()
    ]
    if not words:
        clean_desc = " ".join(
            w for w in (description or "").split()
            if re.sub(r"[^a-zA-ZçğıöşüÇĞİÖŞÜ0-9]", "", w.lower()) not in exclude
        )
        return (clean_desc or "popüler bilim").strip()[:50]
    return " ".join(w for w, _ in Counter(words).most_common(4))


def format_count(count: int | float | None) -> str:
    """Sayısal veriyi (ör: 6630000) insan tarafından okunabilir metne dönüştürür (6.63M)."""
    if count is None:
        return "Bilinmiyor"
    val = float(count)
    if val >= 1_000_000_000:
        return f"{val / 1_000_000_000:.2f}B"
    if val >= 1_000_000:
        return f"{val / 1_000_000:.2f}M"
    if val >= 1_000:
        return f"{val / 1_000:.1f}K"
    return str(int(val))


def _clean_channel_name(raw_info: dict[str, object], base_url: str) -> str:
    raw = str(raw_info.get("channel") or raw_info.get("uploader") or raw_info.get("title") or "").strip()
    if raw.endswith(" - YouTube"):
        raw = raw[:-10].strip()
    return raw or _extract_handle_slug(base_url)


def _extract_tab_entries(
    tab_url: str,
    item_type: str,
    time_map: dict[str, str],
    fallback_channel_name: str = "",
) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    opts = {
        "extract_flat": True,
        "playlist_items": "1:100",
        "quiet": True,
        "skip_download": True,
        "no_warnings": True,
        "socket_timeout": 8,
    }
    now_ts = time.time()
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(tab_url, download=False) or {}
            for entry in info.get("entries", []):
                if not (entry and entry.get("title")):
                    continue
                v_id = entry.get("id")
                t_text = time_map.get(str(v_id)) if v_id else None
                days_ago, publish_date = _resolve_entry_publish_info(entry, t_text, now_ts)
                default_text, time_period = _format_days_ago_text(days_ago)
                url_prefix = "shorts/" if item_type == "short" else "watch?v="
                entry_channel = (
                    str(entry.get("channel") or entry.get("uploader") or entry.get("uploader_id") or fallback_channel_name or "").strip()
                    or None
                )
                items.append({
                    "id": v_id,
                    "type": item_type,
                    "title": entry.get("title"),
                    "url": f"https://www.youtube.com/{url_prefix}{v_id}" if v_id else None,
                    "view_count": entry.get("view_count"),
                    "duration": entry.get("duration"),
                    "channel_name": entry_channel,
                    "published_text": t_text or default_text,
                    "publish_date": publish_date,
                    "days_ago": days_ago,
                    "time_period": time_period,
                })
    except Exception as err:
        logger.warning("yt_dlp_channel_tab_extract_failed", url=tab_url, error=str(err))
    _enrich_missing_dates(items, now_ts)
    return items


def _niche_stems(text: str) -> set[str]:
    stems: set[str] = set()
    for tok in re.findall(r"[a-zçğıöşü0-9]{4,}", text.replace("İ", "i").lower()):
        if tok in _STOPWORDS:
            continue
        stems.add(tok)
        if len(tok) >= 5:
            stems.add(tok[:5])
    return stems


def _filter_and_rank_by_niche(items: list[dict[str, object]], niche_text: str) -> list[dict[str, object]]:
    q_stems = _niche_stems(niche_text)
    if not q_stems:
        return items
    scored: list[tuple[int, int, dict[str, object]]] = []
    for it in items:
        blob = f"{it.get('title', '')} {it.get('channel_name', '')}"
        overlap = len(q_stems & _niche_stems(blob))
        vc = it.get("view_count")
        views = int(vc) if isinstance(vc, (int, float)) else 0
        scored.append((overlap, views, it))
    matched = [row for row in scored if row[0] > 0]
    chosen = matched if matched else scored
    chosen.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [r[2] for r in chosen]


def _broaden_short_queries(niche_query: str) -> list[str]:
    words = [w for w in niche_query.strip().split() if w][:3]
    second = words[1] if len(words) >= 2 else ""
    cands = (" ".join(words), " ".join(words[:2]), second, words[0] if words else "")
    return list(dict.fromkeys(c for c in cands if c))[:4]


def _discover_peer_pair(
    niche_query: str, rel: str, channel_id: str, channel_name: str, target_handle: str, own_ids: set[str],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    en_q = translate_niche_to_global_en(niche_query, rel)
    peer_shorts, peer_longs = discover_peer_benchmarks(
        en_q, target_channel_id=channel_id, target_channel_name=channel_name,
        target_handle=target_handle, own_video_ids=own_ids, max_shorts=10, max_longs=6,
    )
    narrow_q = " ".join(en_q.split()[:2])
    if len(peer_shorts) < 4 and narrow_q and narrow_q != en_q:
        extra_shorts, _ = discover_peer_benchmarks(
            narrow_q, target_channel_id=channel_id, target_channel_name=channel_name,
            target_handle=target_handle, own_video_ids=own_ids, max_shorts=10, max_longs=0,
        )
        peer_shorts = merge_diversified_shorts(peer_shorts, extra_shorts, max_shorts=10, max_per_channel=2)
    return peer_shorts, peer_longs


def _fallback_short_benchmarks(
    queries: list[str], filter_ext: Callable[[list[dict[str, object]], bool, int], list[dict[str, object]]], rel: str,
) -> list[dict[str, object]]:
    shorts_out = filter_ext(_search_youtube_shorts_sync(queries[0], 14), True, 10)
    seen_short = {str(x.get("video_id") or x.get("id") or "") for x in shorts_out}
    for q_alt in queries[1:]:
        if len(shorts_out) >= 5:
            break
        for item in filter_ext(_search_youtube_shorts_sync(q_alt, 14), True, 10):
            vid = str(item.get("video_id") or item.get("id") or "")
            if vid and vid not in seen_short:
                shorts_out.append(item)
                seen_short.add(vid)
                if len(shorts_out) >= 10:
                    break
    return _filter_and_rank_by_niche(shorts_out, rel)


def _collect_external_benchmarks(
    niche_query: str, channel_id: str, channel_name: str, base_url: str, own_videos: list[dict[str, object]],
    relevance_text: str = "",
) -> list[dict[str, object]]:
    queries = _broaden_short_queries(niche_query)
    if not queries:
        return []
    own_ids = {str(v.get("id") or "") for v in own_videos if v.get("id")}
    target_handle = _extract_handle_slug(base_url)

    def _filter_ext(raw: list[dict[str, object]], shorts_only: bool, limit: int) -> list[dict[str, object]]:
        return enrich_and_filter_external_prototypes(
            raw, target_channel_id=channel_id, target_channel_name=channel_name, target_handle=target_handle,
            own_video_ids=own_ids, min_views=10_000, min_likes=250, shorts_only=shorts_only, limit=limit,
        )

    rel = f"{niche_query} {relevance_text}".strip()
    peer_shorts, peer_longs = _discover_peer_pair(niche_query, rel, channel_id, channel_name, target_handle, own_ids)
    if len(peer_shorts) >= 3:
        shorts_ranked = peer_shorts
    else:
        shorts_ranked = merge_diversified_shorts(
            peer_shorts, _fallback_short_benchmarks(queries, _filter_ext, rel), max_shorts=10, max_per_channel=2
        )
    longs_ranked = peer_longs or _filter_and_rank_by_niche(_filter_ext(_search_youtube_ytdlp_sync(queries[0], 6), False, 6), rel)
    seen_ids = {str(x.get("video_id") or x.get("id") or "") for x in shorts_ranked}
    return (shorts_ranked + [x for x in longs_ranked if str(x.get("video_id") or x.get("id") or "") not in seen_ids])[:16]


async def refresh_external_benchmarks(
    niche_query: str, channel_id: str, channel_name: str, base_url: str, own_videos: list[dict[str, object]],
    relevance_text: str = "",
) -> list[dict[str, object]]:
    """Yalnızca dış niş Shorts/video benchmark listesini yeniler."""
    return await asyncio.to_thread(
        _collect_external_benchmarks, niche_query, channel_id, channel_name, base_url, own_videos, relevance_text
    )


def _fetch_main_channel_meta_sync(
    base_url: str, channel_url: str
) -> tuple[str | None, int | None, str, str, str]:
    main_opts = {"extract_flat": True, "playlist_items": "1:2", "quiet": True, "skip_download": True, "no_warnings": True, "socket_timeout": 8}
    avatar_url: str | None = None
    subscribers: int | None = None
    channel_name = description = channel_id = ""
    try:
        with yt_dlp.YoutubeDL(main_opts) as ydl:
            info = ydl.extract_info(base_url, download=False) or {}
            channel_name = _clean_channel_name(info, base_url)
            description, channel_id = info.get("description") or "", info.get("channel_id") or ""
            subscribers = info.get("channel_follower_count")
            thumbnails = info.get("thumbnails", [])
            avatar_url = next((t.get("url") for t in thumbnails if "avatar" in t.get("id", "") or "avatar" in t.get("url", "")), thumbnails[-1].get("url") if thumbnails else None)
    except Exception as err:
        logger.warning("yt_dlp_main_channel_extract_failed", url=channel_url, error=str(err))
    return avatar_url, subscribers, channel_name, description, channel_id


def _fetch_videos_bundle_sync(base_url: str) -> tuple[dict[str, int | None], list[dict[str, object]]]:
    video_time_map, totals = _get_channel_tab_time_map_and_totals(f"{base_url}/videos")
    videos = _extract_tab_entries(f"{base_url}/videos", "video", video_time_map)
    return totals, videos


def _fetch_shorts_bundle_sync(base_url: str) -> list[dict[str, object]]:
    shorts_time_map = _get_channel_tab_time_map(f"{base_url}/shorts")
    return _extract_tab_entries(f"{base_url}/shorts", "short", shorts_time_map)


def _extract_channel_sync(channel_url: str, niche_hint: str = "") -> dict[str, object]:
    """yt-dlp kullanarak YouTube kanalından gerçek üstverileri, genişletilmiş video ve Shorts havuzunu çeker."""
    base_url = channel_url.strip().rstrip("/")
    if not base_url.startswith("http"):
        base_url = f"https://www.youtube.com/{base_url}"

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_main = pool.submit(_fetch_main_channel_meta_sync, base_url, channel_url)
        f_vid = pool.submit(_fetch_videos_bundle_sync, base_url)
        f_short = pool.submit(_fetch_shorts_bundle_sync, base_url)
        avatar_url, subscribers, channel_name, description, channel_id = f_main.result()
        totals, videos = f_vid.result()
        shorts = f_short.result()

    channel_name = channel_name or _extract_handle_slug(base_url)
    for item in videos + shorts:
        if not item.get("channel_name") and channel_name:
            item["channel_name"] = channel_name

    all_views = [int(vc) for v in (videos + shorts) for vc in [v.get("view_count")] if isinstance(vc, (int, float))]
    sample_total_views = sum(all_views) if all_views else 0
    avg_views = round(sample_total_views / len(all_views)) if all_views else None
    analytics = compute_channel_analytics(videos, shorts)
    handle_slug = _extract_handle_slug(base_url)
    clean_hint = " ".join(niche_hint.strip().split())[:50]
    niche_query = clean_hint if clean_hint else infer_channel_niche_query(f"{channel_name} {handle_slug}".strip(), description, videos, shorts)
    niche_benchmarks = _collect_external_benchmarks(niche_query, channel_id, channel_name, base_url, videos + shorts)

    real_total_videos = totals.get("total_videos") or (len(videos) + len(shorts))
    real_total_views = totals.get("total_views") or sample_total_views

    return {
        "channel_name": channel_name, "channel_id": channel_id, "channel_url": channel_url,
        "avatar_url": avatar_url, "description": description, "subscribers": subscribers,
        "subscribers_formatted": format_count(subscribers) if subscribers is not None else None,
        "channel_total_videos": real_total_videos,
        "channel_total_videos_formatted": format_count(real_total_videos),
        "channel_total_views": real_total_views,
        "channel_total_views_formatted": format_count(real_total_views) if real_total_views else None,
        "videos": videos, "shorts": shorts, "niche_query": niche_query, "niche_benchmarks": niche_benchmarks,
        "benchmarks_version": BENCHMARKS_VERSION, "total_fetched_videos": len(videos), "total_fetched_shorts": len(shorts),
        "avg_views_sample": avg_views, "avg_views_formatted": format_count(avg_views) if avg_views is not None else None,
        "analytics": analytics, "fetched_at": time.time(), "is_live": True,
    }


def _clear_inflight_stats(key: tuple[int, str], _done: object) -> None:
    _INFLIGHT_STATS.pop(key, None)


async def fetch_channel_live_stats(channel_url: str, force_refresh: bool = False, niche_hint: str = "") -> dict[str, object]:
    """Verilen YouTube kanal bağlantısından gerçek istatistikleri asenkron çeker."""
    clean_hint = " ".join(niche_hint.strip().split())[:50]
    base_key = channel_url.strip().lower()
    cache_key = f"{base_key}::{clean_hint.lower()}" if clean_hint else base_key
    now = time.time()

    if not force_refresh and cache_key in _STATS_CACHE:
        cached_time, cached_data = _STATS_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    loop = asyncio.get_running_loop()
    inflight_key = (id(loop), cache_key)
    task = _INFLIGHT_STATS.get(inflight_key)
    if task is None or task.done():
        async def _run_and_cache() -> dict[str, object]:
            args: tuple[str, ...] = (channel_url, clean_hint) if clean_hint else (channel_url,)
            result = await asyncio.to_thread(_extract_channel_sync, *args)
            _STATS_CACHE[cache_key] = (time.time(), result)
            return result

        task = asyncio.create_task(_run_and_cache())
        _INFLIGHT_STATS[inflight_key] = task
        task.add_done_callback(partial(_clear_inflight_stats, inflight_key))

    return await asyncio.shield(task)


def _video_item_key(item: dict[str, object]) -> str:
    for field in ("id", "video_id", "url"):
        val = str(item.get(field) or "").strip()
        if val:
            return val
    return ""


def dict_list(raw: object) -> list[dict[str, object]]:
    if not isinstance(raw, list):
        return []
    return [dict(it) for it in raw if isinstance(it, dict)]


def _merge_video_list(old_raw: object, new_raw: object) -> list[dict[str, object]]:
    old_items = dict_list(old_raw)
    old_by_key = {k: it for it in old_items if (k := _video_item_key(it))}
    merged: list[dict[str, object]] = []
    seen: set[str] = set()
    for item in dict_list(new_raw):
        key = _video_item_key(item)
        if key and key in seen:
            continue
        prev = old_by_key.get(key) if key else None
        merged.append({**prev, **item} if prev else item)
        if key:
            seen.add(key)
    for item in old_items:
        key = _video_item_key(item)
        if not key or key not in seen:
            merged.append(item)
            if key:
                seen.add(key)
    return merged


def merge_live_stats(
    old_data: dict[str, object], new_data: dict[str, object], *, replace_benchmarks: bool = False
) -> dict[str, object]:
    """Eski ve yeni kanal istatistiklerini ID/URL üzerinden artımlı birleştirir."""
    merged: dict[str, object] = {**old_data, **new_data}
    if not str(new_data.get("avatar_url") or "").strip() and str(old_data.get("avatar_url") or "").strip():
        merged["avatar_url"] = old_data["avatar_url"]
    for list_key in ("videos", "shorts"):
        merged[list_key] = _merge_video_list(old_data.get(list_key), new_data.get(list_key))
    fresh_bench = dict_list(new_data.get("niche_benchmarks"))
    merged["niche_benchmarks"] = (
        fresh_bench if (replace_benchmarks and fresh_bench)
        else _merge_video_list(old_data.get("niche_benchmarks"), new_data.get("niche_benchmarks"))
    )
    videos, shorts = merged.get("videos"), merged.get("shorts")
    if isinstance(videos, list):
        merged["total_fetched_videos"] = len(videos)
    if isinstance(shorts, list):
        merged["total_fetched_shorts"] = len(shorts)
    return merged
