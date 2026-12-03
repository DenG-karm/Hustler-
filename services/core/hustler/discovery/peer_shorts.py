"""Rakip (peer) kanal bazlı viral Shorts ve uzun video benchmark keşif modülü."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import structlog
import yt_dlp

from services.core.hustler.discovery.external_prototypes import _enrich_single_candidate, is_same_channel
from services.core.hustler.discovery.global_niche_filter import (
    build_niche_topic_stems,
    is_non_global_english,
    is_turkish_content,
    title_matches_niche,
    translate_niche_to_global_en,
)
from services.core.hustler.discovery.service import (
    _format_duration_sec,
    _normalize_search_query,
    _score_from_views,
)

__all__ = [
    "BENCHMARKS_VERSION", "build_niche_topic_stems", "discover_peer_benchmarks",
    "is_non_global_english", "is_turkish_content", "merge_diversified_shorts",
    "title_matches_niche", "translate_niche_to_global_en",
]

logger = structlog.get_logger()

BENCHMARKS_VERSION: int = 4

_YT_EN_LOCALE: dict[str, object] = {
    "http_headers": {"Accept-Language": "en-US,en;q=0.9"},
    "extractor_args": {"youtube": {"lang": ["en"]}},
}

_SEARCH_OPTS: dict[str, object] = {
    "extract_flat": True,
    "quiet": True,
    "skip_download": True,
    "no_warnings": True,
    "socket_timeout": 8,
    **_YT_EN_LOCALE,
}

_SHORTS_TAB_OPTS: dict[str, object] = {
    "extract_flat": True,
    "playlist_items": "1:35",
    "quiet": True,
    "skip_download": True,
    "no_warnings": True,
    "socket_timeout": 6,
    **_YT_EN_LOCALE,
}


@dataclass(frozen=True)
class _PeerChannel:
    channel_id: str
    channel_name: str
    uploader_id: str
    channel_url: str


def _to_int(val: object) -> int:
    if isinstance(val, bool):
        return 0
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str) and val.strip().isdigit():
        return int(val.strip())
    return 0


def _extract_hook(entry: dict[str, object], title: str) -> str:
    raw_desc = str(entry.get("description") or "").strip()
    first_line = next((ln.strip() for ln in raw_desc.splitlines() if ln.strip()), "")
    return (first_line or title)[:110]


def _peer_key(item: dict[str, object]) -> str:
    cid = str(item.get("channel_id") or "").strip()
    if cid:
        return cid
    return str(item.get("channel_name") or "").strip().lower()


def _build_benchmark_item(
    *,
    vid: str,
    title: str,
    hook: str,
    topic: str,
    views: int,
    likes: int,
    dur: int,
    fmt: str,
    channel_name: str,
    channel_id: str,
    uploader_id: str,
    channel_url: str,
) -> dict[str, object]:
    url_prefix = "shorts/" if fmt == "short" else "watch?v="
    return {
        "video_id": vid,
        "id": vid,
        "title": title,
        "hook": hook,
        "score": _score_from_views(views),
        "topic": topic,
        "view_count": views,
        "like_count": likes,
        "duration": dur,
        "duration_text": _format_duration_sec(dur)[0],
        "format": fmt,
        "channel_name": channel_name or "YouTube",
        "channel_id": channel_id,
        "uploader_id": uploader_id,
        "channel_url": channel_url,
        "url": f"https://www.youtube.com/{url_prefix}{vid}",
    }


def _fetch_search_entries(clean_query: str) -> list[dict[str, object]]:
    try:
        with yt_dlp.YoutubeDL(_SEARCH_OPTS) as ydl:
            info = ydl.extract_info(f"ytsearch20:{clean_query}", download=False) or {}
            raw = info.get("entries") or []
            return [e for e in raw if isinstance(e, dict)]
    except Exception as exc:
        logger.warning("peer_shorts_search_failed", query=clean_query, error=str(exc))
        return []


def _extract_entry_channel(entry: dict[str, object]) -> tuple[str, str, str, str]:
    c_id = str(entry.get("channel_id") or "").strip()
    u_id = str(entry.get("uploader_id") or "").strip()
    c_name = str(entry.get("channel") or entry.get("uploader") or u_id or "").strip()
    c_url = str(entry.get("channel_url") or entry.get("uploader_url") or "").strip()
    if not c_url and c_id:
        c_url = f"https://www.youtube.com/channel/{c_id}"
    return c_id, c_name, u_id, c_url


def _is_long_entry(entry: dict[str, object], dur: int) -> bool:
    raw_url = str(entry.get("url") or entry.get("webpage_url") or "").lower()
    if "/shorts/" in raw_url:
        return False
    return str(entry.get("format") or "").lower() == "video" or dur > 65


def _extract_peers_and_longs(
    entries: list[dict[str, object]],
    clean_query: str,
    target_channel_id: str,
    target_channel_name: str,
    target_handle: str,
    own_video_ids: set[str],
    max_longs: int,
) -> tuple[list[_PeerChannel], list[dict[str, object]]]:
    peers: list[_PeerChannel] = []
    seen_peers: set[str] = set()
    longs: list[dict[str, object]] = []
    seen_longs: set[str] = set()
    for entry in entries:
        vid, title = entry.get("id"), entry.get("title")
        c_id, c_name, u_id, c_url = _extract_entry_channel(entry)
        if is_non_global_english(f"{c_name} {title or ''}", c_name):
            continue
        probe: dict[str, object] = {
            "video_id": str(vid or ""), "channel_id": c_id, "channel_name": c_name,
            "uploader_id": u_id, "channel_url": c_url,
        }
        if is_same_channel(probe, target_channel_id, target_channel_name, target_handle, own_video_ids):
            continue
        p_key = c_id or c_url.rstrip("/").lower()
        if c_url and p_key and p_key not in seen_peers and len(peers) < 12:
            seen_peers.add(p_key)
            peers.append(_PeerChannel(c_id, c_name or "YouTube", u_id, c_url))
        dur = _to_int(entry.get("duration"))
        if isinstance(vid, str) and vid and isinstance(title, str) and title and vid not in seen_longs and _is_long_entry(entry, dur):
            seen_longs.add(vid)
            longs.append(_build_benchmark_item(
                vid=vid, title=title, hook=_extract_hook(entry, title), topic=clean_query,
                views=_to_int(entry.get("view_count")), likes=_to_int(entry.get("like_count")),
                dur=dur, fmt="video", channel_name=c_name, channel_id=c_id, uploader_id=u_id, channel_url=c_url,
            ))
    longs.sort(key=lambda x: _to_int(x.get("view_count")), reverse=True)
    viral_longs = [x for x in longs if _to_int(x.get("view_count")) >= 50_000]
    picked_longs = viral_longs if len(viral_longs) >= 3 else longs
    return peers, picked_longs[: max(0, max_longs)]


def _entry_to_peer_short(entry: object, peer: _PeerChannel, clean_query: str) -> dict[str, object] | None:
    if not isinstance(entry, dict):
        return None
    vid, title = entry.get("id"), entry.get("title")
    if not (isinstance(vid, str) and vid and isinstance(title, str) and title):
        return None
    dur = _to_int(entry.get("duration"))
    if dur > 185:
        return None
    c_id, c_name, u_id, c_url = _extract_entry_channel(entry)
    return _build_benchmark_item(
        vid=vid, title=title, hook=_extract_hook(entry, title), topic=clean_query,
        views=_to_int(entry.get("view_count")), likes=_to_int(entry.get("like_count")),
        dur=dur, fmt="short",
        channel_name=c_name or peer.channel_name,
        channel_id=c_id or peer.channel_id,
        uploader_id=u_id or peer.uploader_id,
        channel_url=c_url or peer.channel_url,
    )


def _fetch_peer_shorts_tab(peer: _PeerChannel, clean_query: str) -> list[dict[str, object]]:
    tab_url = f"{peer.channel_url.rstrip('/')}/shorts"
    items: list[dict[str, object]] = []
    try:
        with yt_dlp.YoutubeDL(_SHORTS_TAB_OPTS) as ydl:
            info = ydl.extract_info(tab_url, download=False) or {}
            for entry in info.get("entries") or []:
                parsed = _entry_to_peer_short(entry, peer, clean_query)
                if parsed is not None:
                    items.append(parsed)
    except Exception:
        return []
    return items


def merge_diversified_shorts(
    primary: list[dict[str, object]],
    extra: list[dict[str, object]],
    *,
    max_shorts: int = 10,
    max_per_channel: int = 2,
) -> list[dict[str, object]]:
    """Benzersiz Shorts adaylarını kanal başına en fazla `max_per_channel` olacak şekilde birleştirir."""
    picked: list[dict[str, object]] = []
    seen_ids: set[str] = set()
    per_peer: dict[str, int] = {}
    for item in [*primary, *extra]:
        vid = str(item.get("video_id") or item.get("id") or "").strip()
        if not vid or vid in seen_ids:
            continue
        pk = _peer_key(item)
        if pk and per_peer.get(pk, 0) >= max_per_channel:
            continue
        seen_ids.add(vid)
        if pk:
            per_peer[pk] = per_peer.get(pk, 0) + 1
        picked.append(item)
        if len(picked) >= max_shorts:
            break
    return picked


def _like_rate(item: dict[str, object]) -> float:
    views, likes = _to_int(item.get("view_count")), _to_int(item.get("like_count"))
    return (likes / views) if views > 0 and likes > 0 else 0.0


def _engagement_score(item: dict[str, object]) -> float:
    views = float(_to_int(item.get("view_count")))
    return views * (0.5 + min(0.15, _like_rate(item)) * 10.0)


def _filter_and_rank_by_engagement(enriched: list[dict[str, object]]) -> list[dict[str, object]]:
    verified = [
        x for x in enriched
        if _to_int(x.get("like_count")) >= 500 and _to_int(x.get("view_count")) >= 25_000 and _like_rate(x) >= 0.01
    ]
    if len(verified) >= 4:
        pool = verified
    else:
        fallback = [
            x for x in enriched
            if _to_int(x.get("view_count")) >= 25_000 and (_to_int(x.get("like_count")) == 0 or _like_rate(x) >= 0.01)
        ]
        pool = fallback if fallback else enriched
    return sorted(pool, key=_engagement_score, reverse=True)


def _rank_and_diversify_shorts(
    raw_items: list[dict[str, object]],
    target_channel_id: str,
    target_channel_name: str,
    target_handle: str,
    own_video_ids: set[str],
    max_shorts: int,
    en_query: str = "",
) -> list[dict[str, object]]:
    unique: list[dict[str, object]] = []
    seen: set[str] = set()
    for item in raw_items:
        vid = str(item.get("video_id") or item.get("id") or "").strip()
        cname = str(item.get("channel_name") or "")
        if not vid or vid in seen or is_non_global_english(f"{cname} {item.get('title', '')}", cname):
            continue
        if is_same_channel(item, target_channel_id, target_channel_name, target_handle, own_video_ids):
            continue
        seen.add(vid)
        unique.append(item)
    stems = build_niche_topic_stems(en_query)
    on_topic = [x for x in unique if title_matches_niche(str(x.get("title") or ""), stems)]
    topic_pool = sorted(on_topic if len(on_topic) >= 3 else unique, key=lambda x: _to_int(x.get("view_count")), reverse=True)
    shortlisted = merge_diversified_shorts(topic_pool, [], max_shorts=12, max_per_channel=3)
    if not shortlisted:
        return []
    with ThreadPoolExecutor(max_workers=6) as pool:
        enriched = [it for it in pool.map(_enrich_single_candidate, shortlisted) if _to_int(it.get("duration")) <= 185]
    ranked = _filter_and_rank_by_engagement(enriched)
    return merge_diversified_shorts(ranked, [], max_shorts=max_shorts, max_per_channel=2)


def discover_peer_benchmarks(
    niche_query: str,
    *,
    target_channel_id: str,
    target_channel_name: str,
    target_handle: str,
    own_video_ids: set[str],
    max_shorts: int = 10,
    max_longs: int = 6,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Niş aramasından rakip kanalları bulur, /shorts sekmelerini paralel tarar ve çeşitlendirir."""
    clean_query = _normalize_search_query(niche_query)
    if not clean_query:
        return [], []
    entries = _fetch_search_entries(clean_query)
    if not entries:
        return [], []
    peers, picked_longs = _extract_peers_and_longs(
        entries, clean_query, target_channel_id, target_channel_name, target_handle, own_video_ids, max_longs
    )
    raw_shorts: list[dict[str, object]] = []
    if peers:
        with ThreadPoolExecutor(max_workers=8) as pool:
            for batch in pool.map(lambda p: _fetch_peer_shorts_tab(p, clean_query), peers):
                raw_shorts.extend(batch)
    picked_shorts = _rank_and_diversify_shorts(
        raw_shorts, target_channel_id, target_channel_name, target_handle, own_video_ids, max_shorts, clean_query
    )
    return picked_shorts[:max_shorts], picked_longs[:max_longs]
