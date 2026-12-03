"""Dış-kanal Shorts prototip doğrulama, zenginleştirme ve izlenme/beğeni baraj modülü."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import re

import yt_dlp

_VID_RE = re.compile(r"^[a-zA-Z0-9_-]{6,32}$")
_SKIP_ID_PREFIXES = ("fallback_", "idea_", "bm_")


def extract_handle_slug(url: str) -> str:
    clean = url.split("?")[0].rstrip("/")
    if "@" in clean:
        handle = clean.split("@", 1)[1].split("/", 1)[0].strip()
        if handle:
            return f"@{handle}"
    parts = [p for p in clean.split("/") if p]
    if parts and parts[-1] not in ("youtube.com", "www.youtube.com", "m.youtube.com", "videos", "shorts"):
        return parts[-1]
    return ""


def _norm_token(raw: str) -> str:
    return re.sub(r"[\s@._-]+", "", raw.strip().lower())


def _to_int(val: object) -> int:
    if isinstance(val, bool):
        return 0
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str) and val.strip().isdigit():
        return int(val.strip())
    return 0


def is_same_channel(
    item: dict[str, object],
    target_channel_id: str,
    target_channel_name: str,
    target_handle: str,
    own_video_ids: set[str],
) -> bool:
    """Öğenin hedef kanala ait olup olmadığını video ID, channel_id, ad ve @handle ile kontrol eder."""
    vid = str(item.get("video_id") or item.get("id") or "").strip()
    if vid and vid in own_video_ids:
        return True
    item_cid = str(item.get("channel_id") or "").strip()
    if target_channel_id and item_cid and item_cid == target_channel_id.strip():
        return True
    targets = {t for t in (_norm_token(target_channel_name), _norm_token(target_handle)) if t}
    if not targets:
        return False
    handle_from_url = extract_handle_slug(str(item.get("channel_url") or ""))
    candidates = (
        str(item.get("channel_name") or ""),
        str(item.get("uploader_id") or ""),
        handle_from_url,
    )
    return any(_norm_token(c) in targets for c in candidates if _norm_token(c))


def _format_dur_text(dur_sec: int, current_text: object) -> str:
    if dur_sec > 0:
        return f"{dur_sec // 60}:{dur_sec % 60:02d}"
    return str(current_text or "0:45")


def _needs_enrichment(item: dict[str, object]) -> bool:
    vid = str(item.get("video_id") or item.get("id") or "").strip()
    if not vid or vid.startswith(_SKIP_ID_PREFIXES) or not _VID_RE.fullmatch(vid):
        return False
    return _to_int(item.get("like_count")) <= 0 or _to_int(item.get("duration")) <= 0


def _is_short_candidate(item: dict[str, object]) -> bool:
    dur = _to_int(item.get("duration"))
    has_shorts_url = "/shorts/" in str(item.get("url") or "").lower()
    if dur > 185 and not has_shorts_url:
        return False
    return (item.get("format") == "short") or has_shorts_url or (0 < dur <= 65)


def _apply_enriched_format(out: dict[str, object], info: dict[str, object]) -> None:
    dur = _to_int(info.get("duration"))
    raw_url = str(info.get("webpage_url") or info.get("original_url") or out.get("url") or "").lower()
    w, h = _to_int(info.get("width")), _to_int(info.get("height"))
    if dur > 0:
        out["duration"] = dur
        out["duration_text"] = _format_dur_text(dur, out.get("duration_text"))
        is_short_media = ("/shorts/" in raw_url) or (h > w > 0 and dur <= 185) or (dur <= 65)
        out["format"] = "short" if is_short_media else "video"
    elif ("/shorts/" in raw_url) or (h > w > 0):
        out["format"] = "short"
    vid = str(out.get("video_id") or out.get("id") or "").strip()
    if out.get("format") == "short" and vid:
        out["url"] = f"https://www.youtube.com/shorts/{vid}"


def _merge_enriched_info(out: dict[str, object], info: dict[str, object]) -> None:
    if _to_int(info.get("view_count")) > 0:
        out["view_count"] = _to_int(info.get("view_count"))
    if _to_int(info.get("like_count")) >= 0 and info.get("like_count") is not None:
        out["like_count"] = _to_int(info.get("like_count"))
    _apply_enriched_format(out, info)
    cname = str(info.get("channel") or info.get("uploader") or "").strip()
    if cname:
        out["channel_name"] = cname
    for k_src, k_dst in (("channel_id", "channel_id"), ("uploader_id", "uploader_id"), ("channel_url", "channel_url")):
        val = str(info.get(k_src) or "").strip()
        if val:
            out[k_dst] = val


def _enrich_single_candidate(item: dict[str, object]) -> dict[str, object]:
    out = dict(item)
    if not _needs_enrichment(out):
        return out
    vid = str(out.get("video_id") or out.get("id") or "").strip()
    is_short = out.get("format") == "short"
    target_url = str(out.get("url") or f"https://www.youtube.com/{'shorts/' if is_short else 'watch?v='}{vid}")
    opts: dict[str, object] = {"skip_download": True, "quiet": True, "no_warnings": True, "socket_timeout": 6, "playlist_items": "1"}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target_url, download=False)
            if isinstance(info, dict) and "entries" not in info:
                _merge_enriched_info(out, info)
    except Exception:
        pass
    return out


def _passes_thresholds(item: dict[str, object], min_views: int, min_likes: int) -> bool:
    views = _to_int(item.get("view_count"))
    likes = _to_int(item.get("like_count"))
    if views < min_views:
        return False
    if min_likes <= 0:
        return True
    return likes >= min_likes or views >= max(min_views * 2, 25_000)


def _rank_key(item: dict[str, object]) -> tuple[int, int]:
    return (_to_int(item.get("view_count")), _to_int(item.get("like_count")))


def _filter_external_initial(
    candidates: list[dict[str, object]],
    target_channel_id: str,
    target_channel_name: str,
    target_handle: str,
    own_ids: set[str],
    shorts_only: bool,
) -> list[dict[str, object]]:
    seen: set[str] = set()
    external: list[dict[str, object]] = []
    for raw in candidates:
        vid = str(raw.get("video_id") or raw.get("id") or "").strip()
        if not vid or vid in seen:
            continue
        if is_same_channel(raw, target_channel_id, target_channel_name, target_handle, own_ids):
            continue
        if shorts_only and not _is_short_candidate(raw):
            continue
        seen.add(vid)
        item = dict(raw)
        if shorts_only:
            item["format"] = "short"
        external.append(item)
    external.sort(key=_rank_key, reverse=True)
    return external


def _apply_relaxed_fill(
    strong: list[dict[str, object]],
    verified: list[dict[str, object]],
) -> list[dict[str, object]]:
    if len(strong) >= 6:
        return strong
    used = {str(x.get("video_id") or x.get("id") or "") for x in strong}
    out = list(strong)
    for item in verified:
        vid = str(item.get("video_id") or item.get("id") or "")
        if vid in used:
            continue
        relaxed = dict(item)
        relaxed["threshold_relaxed"] = True
        out.append(relaxed)
        used.add(vid)
        if len(out) >= 6:
            break
    return out


def enrich_and_filter_external_prototypes(
    candidates: list[dict[str, object]],
    *,
    target_channel_id: str = "",
    target_channel_name: str = "",
    target_handle: str = "",
    own_video_ids: set[str] | None = None,
    min_views: int = 10_000,
    min_likes: int = 250,
    shorts_only: bool = False,
    limit: int = 16,
) -> list[dict[str, object]]:
    """Kendi kanalı %100 dışlar, adayları zenginleştirir ve izlenme/beğeni barajını uygular."""
    own_ids = own_video_ids or set()
    external = _filter_external_initial(
        candidates, target_channel_id, target_channel_name, target_handle, own_ids, shorts_only
    )
    if not external:
        return []

    head = external[:14]
    with ThreadPoolExecutor(max_workers=6) as pool:
        enriched_head = list(pool.map(_enrich_single_candidate, head))
    merged = enriched_head + external[14:]

    verified: list[dict[str, object]] = []
    for item in merged:
        if is_same_channel(item, target_channel_id, target_channel_name, target_handle, own_ids):
            continue
        if shorts_only and not _is_short_candidate(item):
            continue
        verified.append(item)

    verified.sort(key=_rank_key, reverse=True)
    strong = [it for it in verified if _passes_thresholds(it, max(0, min_views), max(0, min_likes))]
    strong.sort(key=_rank_key, reverse=True)
    return _apply_relaxed_fill(strong, verified)[: max(1, limit)]
