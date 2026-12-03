"""Gerçek HD Video B-Roll motoru — YouTube üzerinden sahneye özgü sessiz 720p MP4 B-Roll klipler indirir."""

from __future__ import annotations

import asyncio
from pathlib import Path
import re

import structlog
import yt_dlp

logger = structlog.get_logger()

_MJ_FLAG_RE = re.compile(r"(?:^|\s)--[a-zA-Z0-9_-]+(?:\s+\S+)?")
_APOSTROPHE_SUFFIX_RE = re.compile(r"['’][a-zA-ZçğıöşüÇĞIİÖŞÜ]+")
_WORD_RE = re.compile(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]+")
_NOISE_TOKENS = frozenset({
    "ve", "ile", "bir", "bu", "şu", "o", "ama", "fakat", "çünkü", "neden", "nasıl",
    "gibi", "için", "daha", "en", "çok", "her", "tüm", "olan", "olarak", "kadar",
    "bile", "zaten", "işte", "tam", "şimdi", "böyle", "şöyle", "var", "yok", "de", "da",
    "ki", "mi", "mı", "mu", "mü", "sahne", "kanca", "gelişme", "kapanış", "gerilim",
    "kanıt", "döngü", "video", "fikri", "fikir", "kurgu", "yeni", "proje", "shorts",
    "taslak", "içerik", "örnek", "test", "öneri", "kanal", "dramatic", "cinematic",
    "vertical", "key", "visual", "high", "contrast", "sharp", "focus", "atmospheric",
    "wide", "establishing", "scene", "matching", "story", "setting", "crisp", "detail",
    "dynamic", "tense", "composition", "shadows", "angle", "clean", "evidence", "card",
    "studio", "striking", "unexpected", "reveal", "frame", "bold", "satisfying",
    "circular", "resolution", "linking", "back", "opening", "subject", "ultra",
    "realistic", "4k", "hd", "ar", "16", "shot", "lighting", "moody", "close", "up",
    "in", "to", "of", "the", "and", "for", "with",
})
_GAME_TOKENS = frozenset({
    "game", "gameplay", "oyun", "oyunu", "minecraft", "valorant", "gta", "fortnite",
    "elden", "cs2", "csgo", "fps", "speedrun", "playstation", "xbox", "steam", "rpg", "lol",
    "silent", "hill", "resident", "evil", "capcom", "konami", "souls", "boss", "glitch",
    "remake", "townfall", "hollow", "witcher", "fromsoftware", "horror", "korku", "hız", "koşusu",
    "league", "legends", "garen", "demacia", "riot", "arcane", "dota", "overwatch", "cyberpunk",
    "skyrim", "palworld", "genshin", "helldivers", "dark", "bloodborne", "sekiro", "warhammer",
    "diablo", "baldur", "assassin", "creed",
})
_BAD_TITLE_TOKENS = (
    "fps", "benchmark", "rtx", "gtx", "4090", "5090", "4080", "3090", "pc test", "settings",
    "reaction", "reacts", "tier list", "unboxing", "review", "build guide", "tutorial",
    "lets play", "let's play", "live stream", "full match", "podcast", "interview", "msi afterburner",
)
_BAD_TITLE_RE = re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(t) for t in _BAD_TITLE_TOKENS) + r")(?![a-z0-9])", re.IGNORECASE)
_GOOD_TITLE_TOKENS = (
    "cinematic", "trailer", "teaser", "official", "lore", "cutscene",
    "b-roll", "broll", "stock footage", "no commentary", "short film", "ambient", "4k",
)
_GOOD_TITLE_RE = re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(t) for t in _GOOD_TITLE_TOKENS) + r")(?![a-z0-9])", re.IGNORECASE)
_LORE_OR_CINEMATIC_HINTS = frozenset({
    "hikaye", "hikayesi", "lore", "story", "karakter", "boss", "remake", "garen", "demacia",
    "arcane", "silent", "elden", "witcher", "dark", "souls", "assassin", "resident",
    "diablo", "warhammer", "god", "sekiro", "bloodborne",
})
_YT_FILE_ID_RE = re.compile(r"^yt_(.+)_\d+$")


def _extract_meaningful(raw: str) -> list[str]:
    cleaned = _APOSTROPHE_SUFFIX_RE.sub("", _MJ_FLAG_RE.sub(" ", raw or ""))
    return [w for w in _WORD_RE.findall(cleaned) if len(w) >= 2 and w.lower() not in _NOISE_TOKENS]


def _build_broll_query(raw: str, topic_hint: str = "") -> str:
    """Önce konu kilidi (`topic_hint`), sonra sahne detayıyla gürültüsüz B-Roll arama sorgusu üretir."""
    topic_words = _extract_meaningful(topic_hint)[:4]
    seen = {w.lower() for w in topic_words}
    extra = [w for w in _extract_meaningful(raw) if w.lower() not in seen][:3]
    core = (topic_words + extra)[:6]
    if not core:
        return ""
    core_low = {w.lower() for w in core}
    topic_low = {w.lower() for w in _WORD_RE.findall(_APOSTROPHE_SUFFIX_RE.sub("", topic_hint or ""))}
    is_game = bool(core_low & _GAME_TOKENS)
    is_lore = bool((core_low | topic_low) & _LORE_OR_CINEMATIC_HINTS)
    if is_game and is_lore:
        suffix = "cinematic trailer cutscene"
    elif is_game:
        suffix = "no commentary gameplay"
    else:
        suffix = "cinematic b-roll"
    return f"{' '.join(core)} {suffix}"


def _as_float(val: object) -> float:
    try:
        return float(str(val or 0.0))
    except (TypeError, ValueError):
        return 0.0


def _score_candidate(item: object, q_words: set[str]) -> tuple[int, tuple[str, str, float]] | None:
    if not isinstance(item, dict) or bool(item.get("is_live")) or item.get("live_status") == "is_live":
        return None
    vid_id, dur = str(item.get("id") or "").strip(), _as_float(item.get("duration"))
    if not vid_id or dur < 10.0 or dur > 3600.0:
        return None
    title = str(item.get("title") or "").strip()
    if title and _BAD_TITLE_RE.search(title):
        return None
    good_hits = len({m.group(0).lower() for m in _GOOD_TITLE_RE.finditer(title)}) if title else 0
    title_words = {w.lower() for w in _WORD_RE.findall(title)}
    q_hits = len(q_words & title_words)
    score = (3 * good_hits) + (2 * q_hits) + (1 if 15.0 <= dur <= 360.0 else 0)
    raw_url = str(item.get("url") or item.get("webpage_url") or "").strip()
    url = raw_url if raw_url.startswith("https://") else f"https://www.youtube.com/watch?v={vid_id}"
    return score, (vid_id, url, dur)


def _search_candidates_sync(query: str) -> list[tuple[str, str, float]]:
    opts: dict[str, object] = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True, "socket_timeout": 15}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch8:{query}", download=False)
    except Exception as exc:
        logger.warning("yt_broll_search_failed", query=query, error=str(exc))
        return []
    entries = info.get("entries") if isinstance(info, dict) else None
    if not isinstance(entries, list):
        return []
    q_words = {w.lower() for w in _WORD_RE.findall(query) if len(w) >= 3}
    scored = [res for item in entries if (res := _score_candidate(item, q_words)) is not None]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [cand for _, cand in scored]


def _download_clip_sync(url: str, duration: float, dest: Path, clip_len: float) -> str | None:
    if dest.is_file() and dest.stat().st_size > 1024:
        return dest.as_posix()
    dest.parent.mkdir(parents=True, exist_ok=True)
    opts: dict[str, object] = {
        "outtmpl": str(dest),
        "format": "bestvideo[height<=720][ext=mp4]/best[height<=720][ext=mp4]/best[ext=mp4]/best",
        "noplaylist": True, "quiet": True, "no_warnings": True, "socket_timeout": 15,
    }
    if duration > 45.0:
        start = min(max(15.0, duration * 0.15), 180.0)
        end = min(duration, start + clip_len)
        opts["download_ranges"] = yt_dlp.utils.download_range_func(None, [(start, end)])
        opts["force_keyframes_at_cuts"] = True
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            resolved = _resolve_clip_file(info, ydl, dest)
            return resolved.as_posix() if resolved else None
    except Exception as exc:
        logger.warning("yt_broll_download_failed", url=url, error=str(exc))
        return None


def _resolve_clip_file(info: object, ydl: yt_dlp.YoutubeDL, dest: Path) -> Path | None:
    cands: list[Path] = [dest, dest.with_suffix(".mp4")]
    if isinstance(info, dict):
        req_dl = info.get("requested_downloads")
        if isinstance(req_dl, list) and req_dl and isinstance(req_dl[0], dict):
            fp = str(req_dl[0].get("filepath") or "").strip()
            if fp:
                cands.insert(0, Path(fp))
        prepared = str(ydl.prepare_filename(info) or "").strip()
        if prepared:
            cands.append(Path(prepared))
    return next((p for p in cands if p.is_file() and p.stat().st_size > 1024), None)


def _select_video_buckets(
    queries: list[tuple[int, str, float]], max_videos: int, topic_hint: str = ""
) -> list[tuple[str, str, float, list[tuple[int, float]]]]:
    chosen: dict[str, tuple[str, str, float, list[tuple[int, float]]]] = {}
    fallback_slots: list[tuple[int, float]] = []
    for idx, raw_text, slot_dur in queries:
        q = _build_broll_query(raw_text, topic_hint=topic_hint)
        picked = _pick_unused_candidate(q, chosen) if q and len(chosen) < max_videos else None
        if picked is not None:
            vid_id, url, dur = picked
            chosen[vid_id] = (vid_id, url, dur, [(idx, slot_dur)])
        else:
            fallback_slots.append((idx, slot_dur))
    buckets = list(chosen.values())
    if buckets:
        for pos, slot_pair in enumerate(fallback_slots):
            buckets[pos % len(buckets)][3].append(slot_pair)
    return buckets


def _pick_unused_candidate(
    query: str, chosen: dict[str, tuple[str, str, float, list[tuple[int, float]]]]
) -> tuple[str, str, float] | None:
    for cand in _search_candidates_sync(query):
        if cand[0] not in chosen:
            return cand
    return None


async def fetch_yt_broll_clips(
    channel_id: str, queries: list[tuple[int, str, float]], *, max_videos: int = 3, topic_hint: str = ""
) -> dict[int, tuple[str, float]]:
    """Boş sahneler için paralel en fazla `max_videos` gerçek 720p MP4 B-Roll indirip `mediaOffsetSec` ile dağıtır."""
    if not queries or max_videos <= 0:
        return {}
    buckets = await asyncio.to_thread(_select_video_buckets, queries, max_videos, topic_hint)
    if not buckets:
        return {}
    safe_ch = re.sub(r"[^a-zA-Z0-9_-]", "_", channel_id) or "default"
    broll_dir, sem = Path("media") / "channels" / safe_ch / "broll", asyncio.Semaphore(3)

    async def _dl_bucket(vid_id: str, url: str, dur: float, assigned: list[tuple[int, float]]) -> dict[int, tuple[str, float]]:
        clip_len = min(14.0, max(6.0, sum(max(1.0, d) for _, d in assigned)))
        dest = broll_dir / f"yt_{re.sub(r'[^a-zA-Z0-9_-]', '_', vid_id)}_{assigned[0][0]}.mp4"
        async with sem:
            try:
                clip_path = await asyncio.wait_for(asyncio.to_thread(_download_clip_sync, url, dur, dest, clip_len), timeout=25.0)
            except asyncio.TimeoutError:
                return {}
        if not clip_path:
            return {}
        cursor, mapped = 0.0, {}
        for slot_idx, slot_dur in assigned:
            mapped[slot_idx] = (clip_path, round(min(cursor, max(0.0, clip_len - max(1.0, slot_dur))), 2))
            cursor = round(cursor + 3.5, 2)
        return mapped

    results = await asyncio.gather(*(_dl_bucket(v, u, d, s) for v, u, d, s in buckets))
    merged: dict[int, tuple[str, float]] = {}
    for item in results:
        merged.update(item)
    return merged


def extract_yt_broll_ids(slots: list[dict[str, object]]) -> set[str]:
    """Sahne medya yollarındaki `yt_<vid_id>_<idx>` dosya adlarından YouTube video kimliklerini çıkarır."""
    ids: set[str] = set()
    for slot in slots:
        mp = str(slot.get("media_path") or "").strip()
        if not mp:
            continue
        stem = Path(mp).stem
        if not stem.startswith("yt_"):
            continue
        matched = _YT_FILE_ID_RE.match(stem)
        ids.add(matched.group(1) if matched else stem[3:])
    return ids


async def fetch_single_yt_broll_clip(
    channel_id: str,
    slot_idx: int,
    query_text: str,
    slot_dur: float,
    *,
    topic_hint: str = "",
    exclude_ids: set[str] | None = None,
) -> tuple[str, float] | None:
    """Tek bir sahne için diğer sahnelerdeki kimlikleri dışlayarak benzersiz, temiz 720p MP4 B-Roll indirir."""
    q = _build_broll_query(query_text, topic_hint=topic_hint) or _build_broll_query(topic_hint)
    if not q:
        return None
    cands = await asyncio.to_thread(_search_candidates_sync, q)
    excluded = exclude_ids or set()
    picked = next((c for c in cands if c[0] not in excluded), None)
    if picked is None:
        return None
    vid_id, url, dur = picked
    safe_ch = re.sub(r"[^a-zA-Z0-9_-]", "_", channel_id) or "default"
    safe_vid = re.sub(r"[^a-zA-Z0-9_-]", "_", vid_id)
    dest = Path("media") / "channels" / safe_ch / "broll" / f"yt_{safe_vid}_{slot_idx}.mp4"
    clip_len = min(14.0, max(6.0, max(1.0, slot_dur) + 2.0))
    try:
        clip_path = await asyncio.wait_for(asyncio.to_thread(_download_clip_sync, url, dur, dest, clip_len), timeout=25.0)
    except asyncio.TimeoutError:
        return None
    return (clip_path, 0.0) if clip_path else None
