"""Niş-bağımsız Gemini + Google Search Grounding web araştırma servisi (Aşama 22)."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Literal

import httpx
import structlog

from services.core.hustler.api.routes.pipeline import _resolve_env_key

logger = structlog.get_logger()

_GEMINI_FLASH_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"


@dataclass(frozen=True)
class ResearchPack:
    summary: str
    facts: list[str] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)
    provider: Literal["gemini_grounding", "offline_fallback"] = "offline_fallback"

    def to_dict(self) -> dict[str, object]:
        return {
            "summary": self.summary,
            "facts": list(self.facts),
            "sources": [dict(s) for s in self.sources],
            "provider": self.provider,
        }


def _offline_pack(summary: str = "") -> ResearchPack:
    return ResearchPack(summary=summary, facts=[], sources=[], provider="offline_fallback")


def _extract_grounding_sources(data: dict[str, object]) -> list[dict[str, str]]:
    cands = data.get("candidates")
    if not isinstance(cands, list) or not cands or not isinstance(cands[0], dict):
        return []
    meta = cands[0].get("groundingMetadata")
    if not isinstance(meta, dict):
        return []
    chunks = meta.get("groundingChunks")
    if not isinstance(chunks, list):
        return []
    seen: set[str] = set()
    sources: list[dict[str, str]] = []
    for ch in chunks:
        if not isinstance(ch, dict):
            continue
        web = ch.get("web")
        if not isinstance(web, dict):
            continue
        url = str(web.get("uri") or web.get("url") or "").strip()
        if not url.startswith(("https://", "http://")) or url in seen:
            continue
        seen.add(url)
        title = str(web.get("title") or url).strip()[:120]
        sources.append({"title": title, "url": url})
        if len(sources) >= 8:
            break
    return sources


def _extract_candidate_text(data: dict[str, object]) -> str:
    cands = data.get("candidates")
    if not isinstance(cands, list) or not cands or not isinstance(cands[0], dict):
        return ""
    content = cands[0].get("content")
    if not isinstance(content, dict):
        return ""
    parts = content.get("parts")
    if not isinstance(parts, list):
        return ""
    return "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()


def _parse_summary_and_facts(raw_text: str) -> tuple[str, list[str]]:
    clean = raw_text.strip()
    if not clean:
        return "", []
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", clean, flags=re.IGNORECASE | re.DOTALL).strip()
    m = re.search(r"\{.*\}", fenced, flags=re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                summary = str(obj.get("summary") or "").strip()
                raw_facts = obj.get("facts")
                facts = [str(x).strip() for x in raw_facts if str(x).strip()] if isinstance(raw_facts, list) else []
                if summary or facts:
                    return summary, facts[:6]
        except Exception:
            pass
    lines = [re.sub(r"^[-*•\d.)\s]+", "", ln).strip() for ln in clean.splitlines() if ln.strip()]
    summary = lines[0] if lines else ""
    facts = [ln for ln in lines[1:] if len(ln) >= 8][:6]
    if not facts and len(lines) == 1:
        facts = [lines[0]]
    return summary, facts


async def run_web_research(
    prompt: str,
    niche_label: str = "",
    audience: str = "",
    *,
    api_key: str | None = None,
    timeout_sec: float = 20.0,
) -> ResearchPack:
    """Herhangi bir nişte güncel bilgi ve doğrulanmış Google Search kaynakları toplar."""
    topic = prompt.strip()
    key = (api_key if api_key is not None else _resolve_env_key("GEMINI_API_KEY")).strip()
    if not topic or not key:
        return _offline_pack()

    niche_ctx = f" Niş: {niche_label.strip()}." if niche_label.strip() else ""
    aud_ctx = f" Hedef kitle: {audience.strip()}." if audience.strip() else ""
    user_prompt = (
        f"Konu: {topic}.{niche_ctx}{aud_ctx} "
        "Güncel, doğrulanabilir 4-5 kısa bilgi maddesi ve 1-2 cümlelik Türkçe özet çıkar. "
        'Yanıtı yalnızca şu JSON biçiminde ver: {"summary": "...", "facts": ["...", "..."]}'
    )
    payload: dict[str, object] = {
        "contents": [{"parts": [{"text": user_prompt}]}],
        "tools": [{"google_search": {}}],
    }
    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.post(_GEMINI_FLASH_URL, headers={"x-goog-api-key": key}, json=payload)
            resp.raise_for_status()
            raw_json = resp.json()
    except Exception as exc:
        logger.warning("web_research_fallback", error=str(exc))
        return _offline_pack()

    if not isinstance(raw_json, dict):
        return _offline_pack()
    data = {str(k): v for k, v in raw_json.items()}
    sources = _extract_grounding_sources(data)
    summary, facts = _parse_summary_and_facts(_extract_candidate_text(data))
    if not summary and not facts and not sources:
        return _offline_pack()
    return ResearchPack(summary=summary, facts=facts, sources=sources, provider="gemini_grounding")
