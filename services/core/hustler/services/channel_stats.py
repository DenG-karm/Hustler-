from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import re
import time
import urllib.request
from collections import Counter
import structlog
import yt_dlp
from services.core.hustler.discovery.service import (
    _search_youtube_shorts_sync,
    _search_youtube_ytdlp_sync,
)
from services.core.hustler.services.channel_analytics import compute_channel_analytics

logger = structlog.get_logger()

_STOPWORDS: set[str] = {
    "ve", "ile", "bir", "bu", "da", "de", "için", "nasıl", "neden", "ne", "olan",
    "daha", "çok", "en", "mi", "mı", "mu", "mü", "gibi", "kadar", "sonra", "önce",
    "ama", "fakat", "veya", "ya", "ki", "her", "hiç", "var", "yok", "shorts", "short",
    "video", "youtube", "official", "resmi", "kanal", "kanalı", "the", "and", "for",
    "with", "that", "this", "from", "what", "how", "why", "who", "are", "was", "were",
}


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
    combined = sorted(
        videos + shorts,
        key=lambda x: int(str(x.get("view_count") or 0)),
        reverse=True,
    )
    corpus: list[str] = []
    for item in combined[:15]:
        t = str(item.get("title") or "").strip()
        if t:
            corpus.append(t)
    if description:
        corpus.append(description[:200])

    exclude = _brand_exclude_tokens(channel_name, channel_url)
    words: list[str] = []
    for text in corpus:
        for token in re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]{3,}", text.lower()):
            if token not in _STOPWORDS and token not in exclude and not token.isdigit():
                words.append(token)

    if not words:
        clean_desc = " ".join(
            w for w in (description or "").split()
            if re.sub(r"[^a-zA-ZçğıöşüÇĞİÖŞÜ0-9]", "", w.lower()) not in exclude
        )
        return (clean_desc or "popüler bilim").strip()[:50]

    top_terms = [w for w, _ in Counter(words).most_common(4)]
    return " ".join(top_terms)

# 30 dakikalık in-memory önbellek (YouTube istek sınırlarını ve gecikmeyi önler)
_STATS_CACHE: dict[str, tuple[float, dict[str, object]]] = {}
_PUBLISH_DATE_CACHE: dict[str, str] = {}
CACHE_TTL_SECONDS = 1800.0
_VIDEO_ID_RE = re.compile(r"[a-zA-Z0-9_-]{6,32}")
_TIME_UNIT_PATTERNS: tuple[tuple[re.Pattern[str], int], ...] = (
    (re.compile(r"(?<!\w)(?:yıl|years?|yrs?)(?!\w)"), 365),
    (re.compile(r"(?<!\w)(?:ay|months?|mos?)(?!\w)"), 30),
    (re.compile(r"(?<!\w)(?:hafta|hf|weeks?|wks?)(?!\w)"), 7),
    (re.compile(r"(?<!\w)(?:gün|gn|days?)(?!\w)"), 1),
    (re.compile(r"(?<!\w)(?:saat|sa|hours?|hrs?|dakika|dk|minutes?|mins?|saniye|sn|seconds?|secs?)(?!\w)"), 0),
)
_RECENT_LIVE_RE = re.compile(r"(?<!\w)(?:yayında|canlı|live|streamed|az önce|just now|bugün|today)(?!\w)")
_YESTERDAY_RE = re.compile(r"(?<!\w)(?:dün|yesterday)(?!\w)")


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


def _parse_time_text_to_days(text: str | None) -> int:
    """
    YouTube göreceli zaman metnini (ör: '9 gün önce', '3 hf. önce', '1 ay önce', '2 yıl önce')
    gün cinsinden sayısal değere dönüştürür.
    """
    if not text:
        return 9999
    t = text.strip().lower()
    if _YESTERDAY_RE.search(t):
        return 1
    m = re.search(r"(\d+)", t)
    num = int(m.group(1)) if m else 1
    for pat, mult in _TIME_UNIT_PATTERNS:
        if pat.search(t):
            return 1 if mult == 0 else num * mult
    if _RECENT_LIVE_RE.search(t):
        return 1
    return 1


def _resolve_entry_publish_info(
    entry: dict[str, object], t_text: str | None, now_ts: float
) -> tuple[int | None, str | None]:
    raw_ts = entry.get("timestamp") or entry.get("release_timestamp")
    if isinstance(raw_ts, (int, float)) and raw_ts > 0:
        dt_obj = datetime.fromtimestamp(float(raw_ts), tz=timezone.utc).date()
        now_date = datetime.fromtimestamp(now_ts, tz=timezone.utc).date()
        return max(1, (now_date - dt_obj).days), dt_obj.isoformat()
    upload_date = str(entry.get("upload_date") or "").strip()
    if len(upload_date) == 8 and upload_date.isdigit():
        try:
            dt = datetime.strptime(upload_date, "%Y%m%d").replace(tzinfo=timezone.utc).date()
            now_date = datetime.fromtimestamp(now_ts, tz=timezone.utc).date()
            return max(1, (now_date - dt).days), dt.isoformat()
        except ValueError:
            pass
    if t_text:
        return _parse_time_text_to_days(t_text), None
    return None, None


def _resolve_entry_days_ago(entry: dict[str, object], t_text: str | None, now_ts: float) -> int | None:
    return _resolve_entry_publish_info(entry, t_text, now_ts)[0]


def _parse_int_from_text(text: str | None) -> int | None:
    """Metin içerisindeki toplam video veya görüntülenme sayısını ayrıştırır (ör: '1,234 video', '2.4B video', '45.2M görüntüleme')."""
    if not text:
        return None
    t = text.strip().lower()
    m_unit = re.search(r"([\d.,]+)\s*(mr|milyar|b|mn|milyon|m|b|bin|k)\b", t)
    if m_unit:
        raw_num = m_unit.group(1).replace(",", ".")
        unit = m_unit.group(2)
        try:
            val = float(raw_num)
            if unit in ("mr", "milyar", "b") and "bin" not in t:
                return int(val * 1_000_000_000)
            if unit in ("mn", "milyon", "m"):
                return int(val * 1_000_000)
            return int(val * 1_000)
        except ValueError:
            pass
    digits = re.sub(r"[^\d]", "", t)
    return int(digits) if digits else None


def _extract_totals_from_obj(obj: dict[str, object], totals: dict[str, int | None]) -> None:
    for k, v in obj.items():
        if k in ("videoCountText", "videosCountText") and isinstance(v, (str, dict)):
            txt = v if isinstance(v, str) else str(v.get("simpleText") or "")
            parsed = _parse_int_from_text(txt)
            if parsed is not None:
                totals["total_videos"] = parsed
        elif k == "viewCountText" and isinstance(v, (str, dict)) and "videoId" not in obj:
            txt = v if isinstance(v, str) else str(v.get("simpleText") or "")
            parsed = _parse_int_from_text(txt)
            if parsed is not None and parsed > (totals["total_views"] or 0):
                totals["total_views"] = parsed
        elif k == "content" and isinstance(v, str) and len(v) < 40 and any(c.isdigit() for c in v):
            low = v.lower()
            if "video" in low and totals["total_videos"] is None:
                totals["total_videos"] = _parse_int_from_text(v)
            elif "görüntüleme" in low or "views" in low:
                parsed = _parse_int_from_text(v)
                if parsed is not None and parsed > (totals["total_views"] or 0):
                    totals["total_views"] = parsed


def _extract_channel_totals_from_initial_data(data: object) -> dict[str, int | None]:
    """ytInitialData ağacından kanalın gerçek toplam video sayısını ve tüm zamanlar izlenmesini çıkarır."""
    totals: dict[str, int | None] = {"total_videos": None, "total_views": None}

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            _extract_totals_from_obj(obj, totals)
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(data)
    return totals


def _get_channel_tab_time_map_and_totals(tab_url: str) -> tuple[dict[str, str], dict[str, int | None]]:
    """
    YouTube web sekmesinden HTML parse ederek hem video ID -> yayınlanma zamanı haritasını
    hem de kanalın gerçek tüm zamanlar toplam video/izlenme sayılarını çıkarır.
    """
    time_map: dict[str, str] = {}
    totals: dict[str, int | None] = {"total_videos": None, "total_views": None}
    try:
        req = urllib.request.Request(
            tab_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.6261.94 Safari/537.36",
                "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            },
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        m = re.search(r"var ytInitialData\s*=\s*({.+?});</script>", html)
        if not m:
            m = re.search(r"ytInitialData\s*=\s*({.+?});", html)
        if m:
            data = json.loads(m.group(1))
            _collect_video_times(data, time_map)
            totals = _extract_channel_totals_from_initial_data(data)
    except Exception as err:
        logger.debug("channel_tab_html_scrape_skipped", url=tab_url, error=str(err))

    return time_map, totals


def _get_channel_tab_time_map(tab_url: str) -> dict[str, str]:
    time_map, _ = _get_channel_tab_time_map_and_totals(tab_url)
    return time_map


def _collect_video_times(data: object, time_map: dict[str, str]) -> dict[str, str]:
    """ytInitialData nesnesi içinde özyinelemeli arama yaparak videoId ve publishedTimeText çiftlerini toplar."""
    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            # videoRenderer veya gridVideoRenderer
            v_id = obj.get("videoId")
            published_text: str | None = None
            if "publishedTimeText" in obj and isinstance(obj["publishedTimeText"], dict):
                published_text = obj["publishedTimeText"].get("simpleText")
            elif "publishedTime" in obj and isinstance(obj["publishedTime"], dict):
                published_text = obj["publishedTime"].get("simpleText")

            if v_id and published_text and isinstance(v_id, str) and isinstance(published_text, str):
                time_map[v_id] = published_text

            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(data)
    return time_map


def _format_days_ago_text(days_ago: int | None) -> tuple[str | None, str]:
    if days_ago is None:
        return None, "all_time"
    if days_ago <= 30:
        return f"{days_ago} gün önce", "month"
    if days_ago <= 365:
        return f"{max(1, days_ago // 30)} ay önce", "year"
    return f"{max(1, days_ago // 365)} yıl önce", "all_time"


def _extract_handle_slug(url: str) -> str:
    clean = url.split("?")[0].rstrip("/")
    if "@" in clean:
        handle = clean.split("@", 1)[1].split("/", 1)[0].strip()
        if handle:
            return f"@{handle}"
    parts = [p for p in clean.split("/") if p]
    if parts and parts[-1] not in ("youtube.com", "www.youtube.com", "m.youtube.com", "videos", "shorts"):
        return parts[-1]
    return ""


def _clean_channel_name(raw_info: dict[str, object], base_url: str) -> str:
    raw = str(raw_info.get("channel") or raw_info.get("uploader") or raw_info.get("title") or "").strip()
    if raw.endswith(" - YouTube"):
        raw = raw[:-10].strip()
    return raw or _extract_handle_slug(base_url)


def _fetch_video_publish_date_sync(video_id: str, is_short: bool) -> str | None:
    vid = video_id.strip()
    if not _VIDEO_ID_RE.fullmatch(vid):
        return None
    cached = _PUBLISH_DATE_CACHE.get(vid)
    if cached is not None:
        return cached
    page_url = f"https://www.youtube.com/{'shorts/' if is_short else 'watch?v='}{vid}"
    req = urllib.request.Request(
        page_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.6261.94 Safari/537.36",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return None
    m = re.search(r'"publishDate"\s*:\s*"(\d{4}-\d{2}-\d{2})"', html) or re.search(
        r'<meta\s+itemprop="uploadDate"\s+content="(\d{4}-\d{2}-\d{2})', html
    )
    if not m:
        return None
    date_str = m.group(1)
    _PUBLISH_DATE_CACHE[vid] = date_str
    return date_str


def _apply_publish_date(item: dict[str, object], pub_date: str, now_ts: float) -> None:
    try:
        dt = datetime.strptime(pub_date, "%Y-%m-%d").replace(tzinfo=timezone.utc).date()
    except ValueError:
        return
    now_date = datetime.fromtimestamp(now_ts, tz=timezone.utc).date()
    days_ago = max(1, (now_date - dt).days)
    default_text, time_period = _format_days_ago_text(days_ago)
    item["publish_date"] = pub_date
    item["days_ago"] = days_ago
    item["time_period"] = time_period
    if not item.get("published_text"):
        item["published_text"] = default_text


def _enrich_missing_dates(items: list[dict[str, object]], now_ts: float, limit: int = 30) -> None:
    targets: list[dict[str, object]] = []
    for item in items:
        if item.get("publish_date"):
            continue
        vid = str(item.get("id") or "").strip()
        if _VIDEO_ID_RE.fullmatch(vid):
            targets.append(item)
            if len(targets) >= limit:
                break
    if not targets:
        return
    with ThreadPoolExecutor(max_workers=6) as pool:
        dates = list(pool.map(lambda it: _fetch_video_publish_date_sync(str(it["id"]), it.get("type") == "short"), targets))
    for item, pub_date in zip(targets, dates):
        if pub_date:
            _apply_publish_date(item, pub_date, now_ts)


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
    _enrich_missing_dates(items, now_ts, limit=30)
    return items


def _norm_channel_token(raw: str) -> str:
    return re.sub(r"[\s@._-]+", "", raw.strip().lower())


def _is_same_channel(
    item: dict[str, object],
    target_channel_id: str,
    target_channel_name: str,
    target_handle: str,
    own_video_ids: set[str],
) -> bool:
    vid = str(item.get("video_id") or item.get("id") or "").strip()
    if vid and vid in own_video_ids:
        return True
    item_cid = str(item.get("channel_id") or "").strip()
    if target_channel_id and item_cid and item_cid == target_channel_id.strip():
        return True
    targets = {t for t in (_norm_channel_token(target_channel_name), _norm_channel_token(target_handle)) if t}
    if not targets:
        return False
    handle_from_url = _extract_handle_slug(str(item.get("channel_url") or ""))
    candidates = (
        str(item.get("channel_name") or ""),
        str(item.get("uploader_id") or ""),
        handle_from_url,
    )
    return any(_norm_channel_token(c) in targets for c in candidates if _norm_channel_token(c))


def _collect_external_benchmarks(
    niche_query: str,
    channel_id: str,
    channel_name: str,
    base_url: str,
    own_videos: list[dict[str, object]],
) -> list[dict[str, object]]:
    if not niche_query:
        return []
    own_ids = {str(v.get("id") or "") for v in own_videos if v.get("id")}
    target_handle = _extract_handle_slug(base_url)
    raw = _search_youtube_shorts_sync(niche_query, max_results=14) + _search_youtube_ytdlp_sync(niche_query, max_results=6)
    seen: set[str] = set()
    benchmarks: list[dict[str, object]] = []
    for item in raw:
        vid = str(item.get("video_id") or item.get("id") or "")
        if not vid or vid in seen or _is_same_channel(item, channel_id, channel_name, target_handle, own_ids):
            continue
        seen.add(vid)
        benchmarks.append(item)
    return benchmarks


def _extract_channel_sync(channel_url: str) -> dict[str, object]:
    """yt-dlp kullanarak YouTube kanalından gerçek üstverileri, genişletilmiş video ve Shorts havuzunu çeker."""
    base_url = channel_url.strip().rstrip("/")
    if not base_url.startswith("http"):
        base_url = f"https://www.youtube.com/{base_url}"

    main_opts = {
        "extract_flat": True,
        "playlist_items": "1:2",
        "quiet": True,
        "skip_download": True,
        "no_warnings": True,
        "socket_timeout": 8,
    }

    avatar_url: str | None = None
    subscribers: int | None = None
    channel_name: str = ""
    description: str = ""
    channel_id: str = ""

    try:
        with yt_dlp.YoutubeDL(main_opts) as ydl:
            info = ydl.extract_info(base_url, download=False) or {}
            channel_name = _clean_channel_name(info, base_url)
            description = info.get("description") or ""
            channel_id = info.get("channel_id") or ""
            subscribers = info.get("channel_follower_count")
            thumbnails = info.get("thumbnails", [])
            avatar_url = next(
                (t.get("url") for t in thumbnails if "avatar" in t.get("id", "") or "avatar" in t.get("url", "")),
                thumbnails[-1].get("url") if thumbnails else None,
            )
    except Exception as err:
        logger.warning("yt_dlp_main_channel_extract_failed", url=channel_url, error=str(err))

    effective_channel_name = channel_name or _extract_handle_slug(base_url)
    channel_name = effective_channel_name
    video_time_map, totals = _get_channel_tab_time_map_and_totals(f"{base_url}/videos")
    shorts_time_map = _get_channel_tab_time_map(f"{base_url}/shorts")
    videos = _extract_tab_entries(f"{base_url}/videos", "video", video_time_map, effective_channel_name)
    shorts = _extract_tab_entries(f"{base_url}/shorts", "short", shorts_time_map, effective_channel_name)

    all_views = [
        int(vc)
        for v in (videos + shorts)
        for vc in [v.get("view_count")]
        if isinstance(vc, (int, float))
    ]
    sample_total_views = sum(all_views) if all_views else 0
    avg_views = round(sample_total_views / len(all_views)) if all_views else None
    analytics = compute_channel_analytics(videos, shorts)
    handle_slug = _extract_handle_slug(base_url)
    brand_hint = f"{channel_name} {handle_slug}".strip()
    niche_query = infer_channel_niche_query(brand_hint, description, videos, shorts)
    niche_benchmarks = _collect_external_benchmarks(niche_query, channel_id, channel_name, base_url, videos + shorts)

    real_total_videos = totals.get("total_videos") or (len(videos) + len(shorts))
    real_total_views = totals.get("total_views") or sample_total_views

    return {
        "channel_name": channel_name,
        "channel_id": channel_id,
        "channel_url": channel_url,
        "avatar_url": avatar_url,
        "description": description,
        "subscribers": subscribers,
        "subscribers_formatted": format_count(subscribers) if subscribers is not None else None,
        "channel_total_videos": real_total_videos,
        "channel_total_videos_formatted": format_count(real_total_videos),
        "channel_total_views": real_total_views,
        "channel_total_views_formatted": format_count(real_total_views) if real_total_views else None,
        "videos": videos,
        "shorts": shorts,
        "niche_query": niche_query,
        "niche_benchmarks": niche_benchmarks,
        "total_fetched_videos": len(videos),
        "total_fetched_shorts": len(shorts),
        "avg_views_sample": avg_views,
        "avg_views_formatted": format_count(avg_views) if avg_views is not None else None,
        "analytics": analytics,
        "fetched_at": time.time(),
        "is_live": True,
    }


async def fetch_channel_live_stats(channel_url: str, force_refresh: bool = False) -> dict[str, object]:
    """Verilen YouTube kanal bağlantısından gerçek istatistikleri asenkron çeker."""
    cache_key = channel_url.strip().lower()
    now = time.time()

    if not force_refresh and cache_key in _STATS_CACHE:
        cached_time, cached_data = _STATS_CACHE[cache_key]
        if now - cached_time < CACHE_TTL_SECONDS:
            return cached_data

    # Ağ çağrısını engellenmeyen arka plan iş parçacığında çalıştır
    result = await asyncio.to_thread(_extract_channel_sync, channel_url)
    _STATS_CACHE[cache_key] = (now, result)
    return result
