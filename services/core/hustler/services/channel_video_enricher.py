"""YouTube kanal sekmesi tarih kazıma ve video yayın tarihi zenginleştirme yardımcıları."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import re
import urllib.request
import structlog

logger = structlog.get_logger()
_PUBLISH_DATE_CACHE: dict[str, str] = {}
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
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.6261.94 Safari/537.36",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _parse_time_text_to_days(text: str | None) -> int:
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
    return 1 if _RECENT_LIVE_RE.search(t) else 1


def _resolve_entry_publish_info(entry: dict[str, object], t_text: str | None, now_ts: float) -> tuple[int | None, str | None]:
    raw_ts = entry.get("timestamp") or entry.get("release_timestamp")
    now_date = datetime.fromtimestamp(now_ts, tz=timezone.utc).date()
    if isinstance(raw_ts, (int, float)) and raw_ts > 0:
        dt_obj = datetime.fromtimestamp(float(raw_ts), tz=timezone.utc).date()
        return max(1, (now_date - dt_obj).days), dt_obj.isoformat()
    upload_date = str(entry.get("upload_date") or "").strip()
    if len(upload_date) == 8 and upload_date.isdigit():
        try:
            dt = datetime.strptime(upload_date, "%Y%m%d").replace(tzinfo=timezone.utc).date()
            return max(1, (now_date - dt).days), dt.isoformat()
        except ValueError:
            pass
    return (_parse_time_text_to_days(t_text), None) if t_text else (None, None)


def _resolve_entry_days_ago(entry: dict[str, object], t_text: str | None, now_ts: float) -> int | None:
    return _resolve_entry_publish_info(entry, t_text, now_ts)[0]


def _parse_int_from_text(text: str | None) -> int | None:
    if not text:
        return None
    t = text.strip().lower()
    m_unit = re.search(r"([\d.,]+)\s*(mr|milyar|b|mn|milyon|m|b|bin|k)\b", t)
    if m_unit:
        raw_num, unit = m_unit.group(1).replace(",", "."), m_unit.group(2)
        try:
            val = float(raw_num)
            if unit in ("mr", "milyar", "b") and "bin" not in t:
                return int(val * 1_000_000_000)
            return int(val * (1_000_000 if unit in ("mn", "milyon", "m") else 1_000))
        except ValueError:
            pass
    digits = re.sub(r"[^\d]", "", t)
    return int(digits) if digits else None


def _read_simple_text(raw: object) -> str:
    return raw if isinstance(raw, str) else (str(raw.get("simpleText") or "") if isinstance(raw, dict) else "")


def _extract_totals_from_obj(obj: dict[str, object], totals: dict[str, int | None]) -> None:
    for k, v in obj.items():
        if k in ("videoCountText", "videosCountText") and isinstance(v, (str, dict)):
            parsed = _parse_int_from_text(_read_simple_text(v))
            if parsed is not None:
                totals["total_videos"] = parsed
        elif k == "viewCountText" and isinstance(v, (str, dict)) and "videoId" not in obj:
            parsed = _parse_int_from_text(_read_simple_text(v))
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


def _walk_json(obj: object, fn: object) -> None:
    if isinstance(obj, dict):
        if callable(fn):
            fn(obj)
        for v in obj.values():
            _walk_json(v, fn)
    elif isinstance(obj, list):
        for item in obj:
            _walk_json(item, fn)


def _extract_channel_totals_from_initial_data(data: object) -> dict[str, int | None]:
    totals: dict[str, int | None] = {"total_videos": None, "total_views": None}
    _walk_json(data, lambda obj: _extract_totals_from_obj(obj, totals))
    return totals


def _collect_video_times(data: object, time_map: dict[str, str]) -> dict[str, str]:
    def visit(obj: dict[str, object]) -> None:
        v_id, pt = obj.get("videoId"), obj.get("publishedTimeText") or obj.get("publishedTime")
        pub_text = pt.get("simpleText") if isinstance(pt, dict) else None
        if isinstance(v_id, str) and isinstance(pub_text, str) and v_id and pub_text:
            time_map[v_id] = pub_text

    _walk_json(data, visit)
    return time_map


def _get_channel_tab_time_map_and_totals(tab_url: str) -> tuple[dict[str, str], dict[str, int | None]]:
    time_map: dict[str, str] = {}
    totals: dict[str, int | None] = {"total_videos": None, "total_views": None}
    try:
        with urllib.request.urlopen(urllib.request.Request(tab_url, headers=_HEADERS), timeout=5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        m = re.search(r"var ytInitialData\s*=\s*({.+?});</script>", html) or re.search(r"ytInitialData\s*=\s*({.+?});", html)
        if m:
            data = json.loads(m.group(1))
            _collect_video_times(data, time_map)
            totals = _extract_channel_totals_from_initial_data(data)
    except Exception as err:
        logger.debug("channel_tab_html_scrape_skipped", url=tab_url, error=str(err))
    return time_map, totals


def _get_channel_tab_time_map(tab_url: str) -> dict[str, str]:
    return _get_channel_tab_time_map_and_totals(tab_url)[0]


def _format_days_ago_text(days_ago: int | None) -> tuple[str | None, str]:
    if days_ago is None:
        return None, "all_time"
    if days_ago <= 30:
        return f"{days_ago} gün önce", "month"
    return (f"{max(1, days_ago // 30)} ay önce", "year") if days_ago <= 365 else (f"{max(1, days_ago // 365)} yıl önce", "all_time")


def _fetch_video_publish_date_sync(video_id: str, is_short: bool) -> str | None:
    vid = video_id.strip()
    if not _VIDEO_ID_RE.fullmatch(vid):
        return None
    if vid in _PUBLISH_DATE_CACHE:
        return _PUBLISH_DATE_CACHE[vid]
    page_url = f"https://www.youtube.com/{'shorts/' if is_short else 'watch?v='}{vid}"
    try:
        with urllib.request.urlopen(urllib.request.Request(page_url, headers=_HEADERS), timeout=3) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return None
    m = re.search(r'"publishDate"\s*:\s*"(\d{4}-\d{2}-\d{2})"', html) or re.search(r'<meta\s+itemprop="uploadDate"\s+content="(\d{4}-\d{2}-\d{2})', html)
    if not m:
        return None
    _PUBLISH_DATE_CACHE[vid] = m.group(1)
    return m.group(1)


def _apply_publish_date(item: dict[str, object], pub_date: str, now_ts: float) -> None:
    try:
        dt = datetime.strptime(pub_date, "%Y-%m-%d").replace(tzinfo=timezone.utc).date()
    except ValueError:
        return
    days_ago = max(1, (datetime.fromtimestamp(now_ts, tz=timezone.utc).date() - dt).days)
    default_text, time_period = _format_days_ago_text(days_ago)
    item["publish_date"], item["days_ago"], item["time_period"] = pub_date, days_ago, time_period
    if not item.get("published_text"):
        item["published_text"] = default_text


def _enrich_missing_dates(items: list[dict[str, object]], now_ts: float, limit: int = 20) -> None:
    targets = [it for it in items if not it.get("publish_date") and _VIDEO_ID_RE.fullmatch(str(it.get("id") or "").strip())][:limit]
    if not targets:
        return
    with ThreadPoolExecutor(max_workers=10) as pool:
        dates = list(pool.map(lambda it: _fetch_video_publish_date_sync(str(it["id"]), it.get("type") == "short"), targets))
    for item, pub_date in zip(targets, dates):
        if pub_date:
            _apply_publish_date(item, pub_date, now_ts)
