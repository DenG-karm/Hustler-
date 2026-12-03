"""Opsiyonel Pexels API üzerinden dikey 9:16 stok video arayan ve önbellekleyen istemci."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re

import httpx
import structlog

from services.core.hustler.api.routes.pipeline import _resolve_env_key

logger = structlog.get_logger()

_PEXELS_SEARCH_URL = "https://api.pexels.com/videos/search"
_MJ_FLAG_RE = re.compile(r"(?:^|\s)--[a-zA-Z0-9_-]+(?:\s+\S+)?")


def _clean_search_query(query: str) -> str:
    stripped = _MJ_FLAG_RE.sub(" ", query or "")
    words = re.findall(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]{2,}", stripped)
    return " ".join(words[:5]).strip()


def _as_int(val: object) -> int:
    try:
        return int(str(val or 0))
    except (TypeError, ValueError):
        return 0


def _pick_portrait_mp4(data: dict[str, object]) -> str | None:
    videos = data.get("videos")
    if not isinstance(videos, list):
        return None
    best_url: str | None = None
    best_h = -1
    for vid in videos:
        if not isinstance(vid, dict):
            continue
        files = vid.get("video_files")
        if not isinstance(files, list):
            continue
        for vf in files:
            if not isinstance(vf, dict):
                continue
            ftype = str(vf.get("file_type") or "")
            link = str(vf.get("link") or "").strip()
            w, h = _as_int(vf.get("width")), _as_int(vf.get("height"))
            if "mp4" not in ftype.lower() or not link.startswith("https://"):
                continue
            if h >= max(1, w) and h <= 1920 and h > best_h:
                best_h, best_url = h, link
    return best_url


async def fetch_pexels_vertical_video(
    query: str, channel_id: str, slot_id: str, *, api_key: str | None = None
) -> str | None:
    """PEXELS_API_KEY varsa 9:16 dikey HD MP4 indirip cache_media/pexels/ altında önbellekler."""
    _ = (channel_id, slot_id)
    key = (api_key if api_key is not None else _resolve_env_key("PEXELS_API_KEY")).strip()
    if not key:
        return None
    clean_q = _clean_search_query(query)
    if not clean_q:
        return None

    digest = hashlib.sha1(clean_q.lower().encode("utf-8")).hexdigest()[:16]
    cache_dir = Path("cache_media") / "pexels"
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / f"{digest}.mp4"
    if dest.is_file() and dest.stat().st_size >= 32:
        return dest.as_posix()

    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            resp = await client.get(
                _PEXELS_SEARCH_URL,
                headers={"Authorization": key},
                params={"query": clean_q, "orientation": "portrait", "per_page": 5},
            )
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, dict):
                return None
            dl_url = _pick_portrait_mp4(payload)
            if not dl_url:
                return None
            vid_resp = await client.get(dl_url)
            vid_resp.raise_for_status()
            if len(vid_resp.content) < 32:
                return None
            dest.write_bytes(vid_resp.content)
            return dest.as_posix()
    except Exception as exc:
        logger.warning("pexels_fetch_failed", query=clean_q, error=str(exc))
        return None
