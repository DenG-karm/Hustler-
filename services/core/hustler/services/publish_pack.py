"""YouTube Shorts Yayın Paketi (Başlıklar, SEO Açıklama, Etiketler, Sabit Yorum, 9:16 Kapak Karesi)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import cast

from fastapi import Request

from services.core.hustler.api.routes.pipeline import _resolve_chat_llm as _resolve_port_llm, _resolve_env_key
from services.core.hustler.infrastructure.win_proc import win_popen_kwargs
from services.core.hustler.services.assistant_router import ChatLlmProto, execute_routed_chat
from services.core.hustler.storage.channels import Channel, ChannelTemplate

_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\uFE0F\u200D]+")
_VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".webm", ".mkv"})


def _clean_line(raw: object, max_len: int = 0) -> str:
    txt = " ".join(_EMOJI_RE.sub("", str(raw or "")).split()).strip()
    return txt[:max_len].strip() if max_len > 0 else txt


def _clean_multiline(raw: object) -> str:
    return "\n".join(" ".join(ln.split()) for ln in _EMOJI_RE.sub("", str(raw or "")).splitlines() if ln.strip())


def _resolve_chat_llm(request: Request) -> ChatLlmProto | None:
    state = getattr(getattr(request, "app", None), "state", None)
    llm = getattr(state, "llm", None) if state is not None else None
    if llm is not None and hasattr(llm, "generate_text"):
        return cast(ChatLlmProto, llm)
    port = _resolve_port_llm(request)
    return cast(ChatLlmProto, port) if port is not None else None


def _parse_profile(channel: Channel) -> dict[str, object]:
    raw = getattr(channel, "profile_json", "") or ""
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return dict(parsed) if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _extract_facts(template: ChannelTemplate) -> list[str]:
    dna = template.template_dna or {}
    res = dna.get("research") if isinstance(dna, dict) else None
    raw = res.get("facts") if isinstance(res, dict) else None
    return [_clean_line(f, 160) for f in raw if _clean_line(f)] if isinstance(raw, list) else []


def extract_cover_frame(channel_id: str, template_id: str, video_path: str, duration_sec: float) -> str:
    """Video dosyasından keskinleştirilmiş 9:16 JPEG kapak karesi çıkarır ve eski kapakları temizler."""
    src_str, ffmpeg = (video_path or "").strip(), shutil.which("ffmpeg")
    if not src_str or not ffmpeg or not Path(src_str).is_file():
        return ""
    safe_ch = re.sub(r"[^a-zA-Z0-9_-]", "_", channel_id) or "default"
    safe_tpl = re.sub(r"[^a-zA-Z0-9_-]", "_", template_id) or "tpl"
    out_dir = Path("assets") / "channels" / safe_ch / "covers"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob(f"{safe_tpl}_cover_*.jpg"):
        old.unlink(missing_ok=True)
    dest = out_dir / f"{safe_tpl}_cover_{int(time.time() * 1000)}.jpg"
    ss = round(min(1.5, max(0.3, float(duration_sec or 0.0) * 0.25)), 2)
    vf = "eq=contrast=1.08:saturation=1.12,unsharp=5:5:0.7:5:5:0.0"
    for seek_at in (f"{ss:.2f}", "0.00"):
        subprocess.run([ffmpeg, "-y", "-ss", seek_at, "-i", src_str, "-vf", vf, "-frames:v", "1", "-q:v", "2", str(dest)],
                       capture_output=True, text=True, timeout=20, check=False, **win_popen_kwargs())
        if dest.is_file() and dest.stat().st_size > 100 and dest.read_bytes()[:2] == b"\xff\xd8":
            return dest.as_posix()
    return ""


def _resolve_cover_source(template: ChannelTemplate) -> str:
    rendered = (template.rendered_output_path or "").strip()
    if rendered and Path(rendered).is_file():
        return rendered
    for sl in template.slots or []:
        mp = str(sl.get("media_path") or "").strip()
        if not mp:
            continue
        is_vid = str(sl.get("media_type") or "") == "video" or Path(mp).suffix.lower() in _VIDEO_SUFFIXES
        if is_vid and Path(mp).is_file():
            return mp
    return ""


def _slug_tag(raw: str) -> str:
    ascii_ish = re.sub(r"[^a-zA-Z0-9çğıöşüÇĞIİÖŞÜ]", "", raw or "")
    return ascii_ish[:24]


def _fallback_pack(
    channel: Channel, template: ChannelTemplate, profile: dict[str, object], facts: list[str],
) -> dict[str, object]:
    topic = _clean_line(template.title or channel.name or "Shorts Analizi", 48) or "Shorts Analizi"
    niche = _clean_line(profile.get("niche_label") or channel.name or "YouTube Shorts", 32) or "Shorts"
    niche_hash = f"#{_slug_tag(niche) or 'hikaye'}"
    titles = [
        _clean_line(f"{topic}: Kimsenin Fark Etmediği Detay", 70),
        _clean_line(f"{topic} Aslında Nasıl Başladı?", 70),
        _clean_line(f"60 Saniyede {topic} Gerçeği", 70),
    ]
    fact_line = f"{facts[0]}\n" if facts else ""
    desc = f"{topic} hakkında dikkat çeken kurgu ve analiz.\n{fact_line}#shorts {niche_hash} #analiz #keşfet"
    raw_kw = profile.get("niche_keywords")
    kw_list = [_clean_line(k, 32) for k in raw_kw if _clean_line(k)] if isinstance(raw_kw, list) else []
    words = [w for w in re.findall(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]{3,}", f"{topic} {niche}") if len(w) >= 3]
    base_tags = [topic, niche, f"{topic} shorts", *kw_list, *words, "youtube shorts", "türkçe shorts", "kısa video", "analiz", "detay"]
    tags: list[str] = []
    for t in base_tags:
        low = t.lower()
        if t and low not in {x.lower() for x in tags}:
            tags.append(t)
    return {
        "titles": titles,
        "description": desc,
        "tags": tags[:10],
        "pinned_comment": f"{topic} hakkında senin favori anın hangisi? Yorumda yaz.",
    }


def _extract_json_obj(raw: str) -> dict[str, object] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(text[start : end + 1])
        return dict(obj) if isinstance(obj, dict) else None
    except Exception:
        return None


def _normalize_pack(parsed: dict[str, object], fallback: dict[str, object]) -> dict[str, object]:
    fb_titles = cast(list[str], fallback["titles"])
    raw_titles = parsed.get("titles")
    titles = [_clean_line(t, 70) for t in raw_titles if _clean_line(t)] if isinstance(raw_titles, list) else []
    titles = [t for i, t in enumerate(titles) if t not in titles[:i]][:3]
    for fb in fb_titles:
        if len(titles) < 3 and fb not in titles:
            titles.append(fb)
    desc = _clean_multiline(parsed.get("description")) or str(fallback["description"])
    if "#shorts" not in desc.lower():
        desc = f"{desc}\n#shorts"
    raw_tags = parsed.get("tags")
    tags = [_clean_line(t, 40) for t in raw_tags if _clean_line(t)] if isinstance(raw_tags, list) else []
    for fb_t in cast(list[str], fallback["tags"]):
        if len(tags) < 10 and fb_t.lower() not in {x.lower() for x in tags}:
            tags.append(fb_t)
    comment = _clean_line(parsed.get("pinned_comment"), 220) or str(fallback["pinned_comment"])
    return {"titles": titles[:3], "description": desc, "tags": tags[:12], "pinned_comment": comment}


async def generate_publish_pack(channel: Channel, template: ChannelTemplate, request: Request) -> dict[str, object]:
    """Video için 3 viral başlık, SEO açıklama, etiketler, sabit yorum ve kapak karesi üretir."""
    profile = _parse_profile(channel)
    facts = _extract_facts(template)
    fallback = _fallback_pack(channel, template, profile, facts)
    llm = _resolve_chat_llm(request)
    gemini_key, groq_key = _resolve_env_key("GEMINI_API_KEY"), _resolve_env_key("GROQ_API_KEY")
    result: dict[str, object] = fallback
    if llm is not None or gemini_key or groq_key:
        prompt = (
            "Sen YouTube Shorts büyüme ve SEO uzmanısın. Aşağıdaki video için Türkçe yayın paketi üret.\n"
            f"KANAL: {channel.name} | Niş: {profile.get('niche_label') or channel.name} | Hedef Kitle: {profile.get('audience') or '-'} | Ton: {profile.get('tone') or '-'}\n"
            f"BAŞLIK: {template.title}\nSENARYO: {(template.narration_script or '')[:700]}\nDOĞRULANMIŞ GERÇEKLER: {facts[:4]}\n"
            "KURALLAR: Yalnızca Türkçe yaz, SIFIR emoji, 3 farklı açılı viral başlık (her biri <= 70 karakter), "
            "2-3 satır SEO açıklaması + #shorts dahil 3-5 hashtag, 8-12 arama etiketi, 1 etkileşim sorusu.\n"
            'YALNIZCA ham JSON döndür: {"titles":["...","...","..."],"description":"...","tags":["..."],"pinned_comment":"..."}'
        )
        raw, _provider, mode = await execute_routed_chat(
            prompt=prompt, model_mode="auto", detail_level="balanced", message=template.title,
            gemini_key=gemini_key, groq_key=groq_key, local_reply_fn=lambda: "", llm=llm,
        )
        parsed = _extract_json_obj(raw) if mode != "local" else None
        if parsed is not None:
            result = _normalize_pack(parsed, fallback)
    cover_src = _resolve_cover_source(template)
    cover_path = await asyncio.to_thread(extract_cover_frame, channel.id, template.id, cover_src, template.duration_sec) if cover_src else ""
    return {**result, "cover_path": cover_path, "generated_at": int(time.time() * 1000)}
