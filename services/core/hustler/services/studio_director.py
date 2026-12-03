"""Stüdyo AI Yönetmen Sohbeti — Kanal bağlamı + Global v4 trendleriyle doğrudan LLM niyet yönlendirmesi."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Literal, cast

from fastapi import Request
import structlog

from services.core.hustler.api.routes.pipeline import _resolve_chat_llm as _resolve_port_llm, _resolve_env_key
from services.core.hustler.services.assistant_router import ChatLlmProto, ModelMode, execute_routed_chat
from services.core.hustler.services.autonomous_producer import _run_audio_step
from services.core.hustler.services.spec_patcher import apply_chat_edit_patch
from services.core.hustler.services.visual_asset_resolver import resolve_slots_visuals
from services.core.hustler.services.yt_broll_client import extract_yt_broll_ids, fetch_single_yt_broll_clip
from services.core.hustler.storage.channels import Channel, ChannelRepository, ChannelTemplate

logger = structlog.get_logger()

StudioIntent = Literal["chat", "brainstorm", "produce", "edit", "fill_media", "clone_reference"]
_INTENT_MAP: dict[str, StudioIntent] = {
    "chat": "chat", "brainstorm": "brainstorm", "produce": "produce",
    "edit": "edit", "fill_media": "fill_media", "clone_reference": "clone_reference",
}
_MODE_MAP: dict[str, ModelMode] = {"fast": "fast", "deep": "deep", "balanced": "auto"}
_PRODUCE_REPLY = "Üretim hattını başlattım: Araştırma → Senaryo → Sahneler → Görseller → Seslendirme hazırlanıyor..."
_FILL_MEDIA_REPLY = "Sahneler görsel katmanıyla dolduruluyor..."
_CLONE_REF_REPLY = "Referans video sökülüp kanalın için özgün kurgu hazırlanıyor..."
_DEGRADED_HUB_REPLY = "AI Yönetmen sohbeti için Ayarlar'dan GEMINI_API_KEY veya GROQ_API_KEY ekleyin; doğrudan bir konu yazıp fikir kartlarından üretime devam edebilirsiniz."
_DEGRADED_CANVAS_REPLY = "AI Yönetmen şu an aktif bir LLM anahtarı olmadan yanıt veremiyor (Ayarlar'dan GEMINI_API_KEY veya GROQ_API_KEY ekleyin). Sahneleriniz değiştirilmedi."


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


def _to_float(val: object) -> float:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    try:
        return float(str(val or 0))
    except Exception:
        return 0.0


def _format_trends(cached_live_stats: dict[str, object] | None) -> str:
    raw = cached_live_stats.get("niche_benchmarks") if isinstance(cached_live_stats, dict) else None
    if not isinstance(raw, list) or not raw:
        return "Henüz senkronize trend yok"
    lines: list[str] = []
    for idx, item in enumerate(raw[:8], start=1):
        if not isinstance(item, dict) or not str(item.get("title") or "").strip():
            continue
        title = str(item["title"]).strip()
        ch_name = str(item.get("channel_name") or "").strip() or "Global"
        lines.append(f"{idx}. [{ch_name}] {title} ({item.get('view_count') or 0} izlenme, {item.get('like_count') or 0} beğeni)")
    return "\n".join(lines) if lines else "Henüz senkronize trend yok"


def _format_canvas_context(template: ChannelTemplate) -> str:
    slots = template.slots or []
    filled = sum(1 for sl in slots if str(sl.get("media_path") or "").strip())
    scenes: list[str] = []
    for idx, sl in enumerate(slots, start=1):
        dur = round(_to_float(sl.get("end_sec")) - _to_float(sl.get("start_sec")), 1)
        raw_media = str(sl.get("media_path") or "").strip()
        media_name = Path(raw_media).name if raw_media else "yok"
        prompt_snip = str(sl.get("prompt") or "").strip()[:60]
        scenes.append(
            f"  {idx}. {sl.get('label') or f'Sahne {idx}'} ({dur}s, kaynak={sl.get('visual_source') or 'boş'}, dosya={media_name}, prompt={prompt_snip!r}): "
            f"{str(sl.get('subtitle') or '')[:90]}"
        )
    dna = template.template_dna or {}
    critic = dna.get("critic") if isinstance(dna, dict) else None
    critic_txt = f"skor={critic.get('overall')}, sorunlar={critic.get('issues') or []}" if isinstance(critic, dict) else "Yok"
    return (
        f"Aktif Proje: {template.title} ({template.duration_sec}s) | Dolu Medya: {filled}/{len(slots)}\n"
        f"Senaryo: {(template.narration_script or '')[:400]}\n"
        f"Altyazı Stili: {json.dumps(template.subtitle_style or {}, ensure_ascii=False)}\n"
        f"Eleştirmen: {critic_txt}\nSahneler:\n" + ("\n".join(scenes) if scenes else "  (Sahne yok)")
    )


def _format_history(history: list[dict[str, str]]) -> str:
    lines = [f"{t.get('role', 'user')}: {str(t.get('text') or '').strip()[:240]}" for t in history[-8:] if str(t.get("text") or "").strip()]
    return "\n".join(lines) if lines else "(İlk mesaj)"


def _build_director_prompt(
    channel: Channel, profile: dict[str, object], template: ChannelTemplate | None,
    message: str, surface: Literal["hub", "canvas"], history: list[dict[str, str]], cached_live_stats: dict[str, object] | None,
) -> str:
    niche = str(profile.get("niche_label") or channel.name).strip()
    raw_kw, raw_titles = profile.get("niche_keywords"), profile.get("top_titles")
    keywords = [str(k) for k in raw_kw[:8]] if isinstance(raw_kw, list) else []
    top_titles = [str(t) for t in raw_titles[:8]] if isinstance(raw_titles, list) else []
    if surface == "canvas" and template is not None:
        canvas_block = _format_canvas_context(template)
    elif surface == "canvas":
        canvas_block = "Aktif Proje: Henüz kaydedilmemiş boş taslak (0 dolu medya — yeni video/içerik üretmek için 'produce' seç)"
    else:
        canvas_block = "Aktif Proje: Yok (Ekran 1 Stüdyo Merkezi)"
    return (
        "Sen Hustler Video Üretim Stüdyosu'nun içindeki aktif AI Yönetmen ve Kurgu Motorusun.\n"
        "Sadece metin modeli DEĞİLSİN: JSON intent çıktınla Hustler motoru gerçek 5 adımlı otonom Shorts üretimi (produce), "
        "referans YouTube videosu DNA sökümü + özgün kurgu (clone_reference), sahneleri görsel/stok/kartla doldurma (fill_media) "
        "ve cerrahi sahne/altyazı düzenlemesi (edit) çalıştırır.\n"
        f"KANAL: {channel.name} | Niş: {niche} | Anahtar Kelimeler: {keywords}\n"
        f"Hedef Kitle: {profile.get('audience') or '-'} | Ton: {profile.get('tone') or '-'} | Stil: {profile.get('content_style') or '-'}\n"
        f"Öne Çıkan Kanal Başlıkları: {top_titles}\nGLOBAL V4 VİRAL REFERANSLAR:\n{_format_trends(cached_live_stats)}\n\n"
        f"YÜZEY: {surface}\n{canvas_block}\n\nSOHBET GEÇMİŞİ:\n{_format_history(history)}\n\nKULLANICI MESAJI: {message}\n\n"
        "KESİN HALÜSİNASYON YASAĞI & NİYET KURALLARI:\n"
        '- ASLA "ben bir metin modeliyim, video veya görsel üretemem/render edemem" deme.\n'
        '- ASLA intent="chat" iken "sahneleri canvas\'a işledim / video hazır / tamamlandı" gibi sahte tamamlanma iddiasında bulunma.\n'
        '- reply HER ZAMAN kullanıcının sorusunu/yorumunu doğal, zeki, doğrudan ve dürüst Türkçe ile yanıtlasın; aynı mesajda hem soru hem düzenleme varsa reply içinde soruyu açıkça cevapla, robotik kalıp kullanma.\n'
        '- Sohbet, strateji, soru/yorum -> "chat". Fikir/hook/konsept önerisi -> "brainstorm" (tam 3 ideas).\n'
        '- Aktif proje boş veya jenerik bir iskeletse (narration_script boş / < 6 kelime ya da "video fikri" gibi konu olmayan başlık + Kanca/Gövde/Kapanış iskeleti) ve kullanıcı görsellerin/altyazıların alakasız olduğunu soruyorsa veya düzeltmek istiyorsa: bunu dürüstçe açıkla (intent="chat" veya "brainstorm") ya da kullanıcı bir konu seçtiyse intent="produce" ile gerçek konu+senaryo+görsel üret; boş iskelet üzerinde körlemesine "edit" çalıştırma.\n'
        '- Mevcut taslakta kullanıcı fikri onaylıyor / "bunu yap / üret / videoyu oluştur / görselini göster" diyorsa -> "produce" (yeni konu/fikirse, refined_prompt doldur) veya "fill_media" (mevcut sahnelere görsel istiyorsa).\n'
        '- refined_prompt HER ZAMAN Türkçe, somut ve kanal nişine uygun olmalı (asla İngilizce jenerik prompt yazma).\n'
        '- Kullanıcı YouTube/referans video URL verip söküm/referans/özgün kurgu istiyorsa -> "clone_reference" ve "reference_url": "https://..." döndür.\n'
        '- Yalnızca surface="canvas" ve gerçek kayıtlı sahneler varken cerrahi sahne/altyazı değişikliği -> "edit" (edit_instruction doldur).\n'
        '- Çoklu istek (aynı mesajda hem senaryo/altyazı düzenlemesi hem de görsel/video yenileme veya yeniden seslendirme isteniyorsa): intent="edit" seç, refresh_media=true ve/veya resynthesize_audio=true döndür.\n'
        '- Aktif projedeki sahnelerin çoğu sadece yazılı yedek kart (data_card / scene_card_) ise ve kullanıcı "sadece yazı var / gerçek video görsel koy / görselleri değiştir" diyorsa intent="fill_media" (altyazı da değişecekse intent="edit" + refresh_media=true) döndür.\n'
        '- reply içinde ASLA "fill_media", "edit", "produce", "clone_reference", "chat", "brainstorm", "template_dna", "canvas" gibi iç teknik/kod isimlerini kullanma ve ASLA "sayfayı yenile" deme; kullanıcıyla yalnızca doğal Türkçe yönetmen diliyle konuş.\n'
        '- KESİNLİKLE hiçbir emoji kullanma (sıfır emoji); yalnızca temiz Türkçe metin yaz.\n\n'
        "YALNIZCA ham JSON döndür:\n"
        '{"intent":"chat|brainstorm|produce|edit|fill_media|clone_reference","reply":"...","refined_prompt":"...",'
        '"edit_instruction":"...","reference_url":"","refresh_media":false,"resynthesize_audio":false,"ideas":[{"title":"...","hook":"...","prompt":"...","reason":"..."}]}'
    )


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


def _normalize_ideas(raw_ideas: object) -> list[dict[str, str]]:
    if not isinstance(raw_ideas, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw_ideas[:3]:
        if not isinstance(item, dict) or not str(item.get("title") or "").strip():
            continue
        title = str(item["title"]).strip()
        out.append({
            "title": title, "hook": str(item.get("hook") or "").strip(),
            "prompt": str(item.get("prompt") or title).strip(), "reason": str(item.get("reason") or "").strip(),
        })
    return out


def _degraded_ideas(channel: Channel, profile: dict[str, object], cached_live_stats: dict[str, object] | None) -> list[dict[str, str]]:
    niche = str(profile.get("niche_label") or channel.name).strip()
    raw = cached_live_stats.get("niche_benchmarks") if isinstance(cached_live_stats, dict) else None
    ideas: list[dict[str, str]] = []
    if isinstance(raw, list):
        for item in raw[:3]:
            if not isinstance(item, dict) or not str(item.get("title") or "").strip():
                continue
            title = str(item["title"]).strip()
            ideas.append({
                "title": title, "hook": f"{title[:55]}...",
                "prompt": f"{niche} nişinde '{title}' referansından ilhamla hızlı tempolu Shorts üret",
                "reason": f"{str(item.get('channel_name') or 'Global').strip()} ({item.get('view_count') or 0} izlenme)",
            })
    return ideas or [{
        "title": f"{niche} — Şaşırtıcı Gerçek", "hook": f"{niche} hakkında kimsenin konuşmadığı detay...",
        "prompt": f"{niche} hakkında şaşırtıcı gerçekle başlayan 35 saniyelik Shorts üret", "reason": "Kanal nişi referansı",
    }]


def _degraded_response(
    channel: Channel, profile: dict[str, object], surface: Literal["hub", "canvas"],
    cached_live_stats: dict[str, object] | None, provider: str = "hustler-local-analyzer",
) -> dict[str, object]:
    ideas = _degraded_ideas(channel, profile, cached_live_stats) if surface == "hub" else []
    reply = _DEGRADED_HUB_REPLY if surface == "hub" else _DEGRADED_CANVAS_REPLY
    return {"intent": "chat", "reply": reply, "ideas": ideas, "degraded": True, "provider": provider}


async def _apply_canvas_edit(
    repo: ChannelRepository, channel: Channel, template: ChannelTemplate,
    edit_instruction: str, mode: Literal["balanced", "fast", "deep"], niche_label: str, request: Request,
) -> tuple[ChannelTemplate, list[str], list[int], object]:
    patch, changes, touched_slots = await apply_chat_edit_patch(template, edit_instruction, mode, niche_label, request)
    raw_slots, raw_cues = patch.get("slots"), patch.get("subtitle_cues")
    raw_style, raw_dna = patch.get("subtitle_style"), patch.get("template_dna")
    updated = await repo.update_template(
        channel.id, template.id,
        slots=[dict(s) for s in raw_slots if isinstance(s, dict)] if isinstance(raw_slots, list) else None,
        narration_script=str(patch.get("narration_script") or template.narration_script),
        subtitle_cues=[dict(c) for c in raw_cues if isinstance(c, dict)] if isinstance(raw_cues, list) else None,
        subtitle_style=dict(raw_style) if isinstance(raw_style, dict) else None,
        template_dna=dict(raw_dna) if isinstance(raw_dna, dict) else None,
    )
    return updated or template, changes, touched_slots, patch.get("critic")


def _clean_edit_changes(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(c) for c in raw if str(c).strip() and "mevcut kurgu korundu" not in str(c).lower()]


def _is_truthy(val: object) -> bool:
    if isinstance(val, bool):
        return val
    return isinstance(val, str) and val.strip().lower() in {"true", "1", "yes"}


def _extract_facts(template: ChannelTemplate) -> list[str]:
    dna = template.template_dna or {}
    res = dna.get("research") if isinstance(dna, dict) else None
    raw = res.get("facts") if isinstance(res, dict) else None
    return [str(f).strip() for f in raw if str(f).strip()] if isinstance(raw, list) else []


async def _apply_director_fill_media(
    repo: ChannelRepository, channel: Channel, template: ChannelTemplate, mode: Literal["balanced", "fast", "deep"],
) -> tuple[ChannelTemplate, dict[str, int]]:
    assets = await repo.list_media_assets(channel.id)
    resolved_slots, vis_summary = await resolve_slots_visuals(
        channel.id, template.slots, assets, facts=_extract_facts(template),
        mode=mode, allow_ai_images=True, replace_fallback_cards=True, topic_hint=template.title,
    )
    dna = dict(template.template_dna or {})
    dna["visual_summary"] = vis_summary
    updated = await repo.update_template(channel.id, template.id, slots=resolved_slots, template_dna=dna)
    return updated or template, vis_summary


async def _refresh_touched_slots_media(
    repo: ChannelRepository, channel: Channel, tpl: ChannelTemplate, touched_slots: list[int],
) -> tuple[ChannelTemplate, dict[str, int] | None, int]:
    slots = [dict(s) for s in tpl.slots]
    replaced = 0
    for idx in touched_slots:
        if idx < 0 or idx >= len(slots):
            continue
        sl = slots[idx]
        q = str(sl.get("search_query") or sl.get("prompt") or sl.get("subtitle") or sl.get("label") or "").strip()
        dur = max(1.0, _to_float(sl.get("end_sec")) - _to_float(sl.get("start_sec")))
        clip = await fetch_single_yt_broll_clip(
            channel.id, idx, q, dur, topic_hint=tpl.title, exclude_ids=extract_yt_broll_ids(slots)
        )
        if clip is None:
            continue
        slots[idx] = {
            **sl, "media_type": "video", "media_path": clip[0],
            "mediaOffsetSec": clip[1], "visual_source": "stock", "keepTemplateAudio": False,
        }
        replaced += 1
    if replaced == 0:
        return tpl, None, 0
    summary: dict[str, int] = {"pool": 0, "data_card": 0, "pexels": 0, "ai_image": 0, "stock": 0}
    for sl in slots:
        src = str(sl.get("visual_source") or "").strip()
        if src in summary and str(sl.get("media_path") or "").strip():
            summary[src] += 1
    dna = dict(tpl.template_dna or {})
    dna["visual_summary"] = summary
    updated = await repo.update_template(channel.id, tpl.id, slots=slots, template_dna=dna)
    return updated or tpl, summary, replaced


async def _apply_composite_post_edit(
    repo: ChannelRepository, channel: Channel, tpl: ChannelTemplate, orig_script: str,
    mode: Literal["balanced", "fast", "deep"], refresh_media: bool, resynth_audio: bool,
    touched_slots: list[int], changes: list[str], request: Request,
) -> tuple[ChannelTemplate, dict[str, int] | None]:
    vis_summary: dict[str, int] | None = None
    if refresh_media:
        if touched_slots and len(touched_slots) < len(tpl.slots):
            tpl, vis_summary, replaced = await _refresh_touched_slots_media(repo, channel, tpl, touched_slots)
            if replaced > 0:
                changes.append("Hedeflenen sahnelerin görsel/B-Roll klibi yenilendi")
        else:
            tpl, vis_summary = await _apply_director_fill_media(repo, channel, tpl, mode)
            changes.append("Sahneler gerçek görsel/B-Roll katmanıyla yenilendi")
    script_changed = (tpl.narration_script or "").strip() != (orig_script or "").strip()
    if (resynth_audio or script_changed) and (tpl.narration_script or "").strip():
        try:
            await _run_audio_step(tpl, tpl.narration_script, tpl.slots, dict(tpl.template_dna or {}), repo, request)
            tpl = (await repo.get_template(channel.id, tpl.id)) or tpl
            changes.append("Seslendirme ve altyazı zamanlaması yenilendi")
        except Exception as exc:
            logger.warning("director_edit_audio_resynth_failed", template_id=tpl.id, error=str(exc))
    return tpl, vis_summary


async def _finalize_director_result(
    parsed: dict[str, object], repo: ChannelRepository, channel: Channel, template: ChannelTemplate | None,
    message: str, surface: Literal["hub", "canvas"], mode: Literal["balanced", "fast", "deep"],
    niche_label: str, provider: str, request: Request,
) -> dict[str, object]:
    intent: StudioIntent = _INTENT_MAP.get(str(parsed.get("intent") or "chat").strip().lower(), "chat")
    if intent == "edit" and template is None:
        intent = "produce" if surface == "canvas" else "chat"
    elif intent == "edit" and surface != "canvas":
        intent = "chat"

    ref_url = str(parsed.get("reference_url") or "").strip()
    if intent == "clone_reference" and not ref_url.startswith(("http://", "https://")):
        intent = "chat"

    raw_reply = str(parsed.get("reply") or "").strip()
    result: dict[str, object] = {
        "intent": intent, "reply": raw_reply or "Hazırım, nasıl ilerleyelim?",
        "ideas": _normalize_ideas(parsed.get("ideas")), "degraded": False, "provider": provider,
    }
    if intent == "produce":
        result["reply"] = raw_reply or _PRODUCE_REPLY
        result["refined_prompt"] = str(parsed.get("refined_prompt") or parsed.get("edit_instruction") or "").strip() or message.strip()
    elif intent == "fill_media":
        result["reply"] = raw_reply or _FILL_MEDIA_REPLY
        if template is not None:
            upd, vis_sum = await _apply_director_fill_media(repo, channel, template, mode)
            result.update({"template": upd.to_dict(), "visual_summary": vis_sum, "changes": ["Sahneler gerçek B-Roll/görsellerle güncellendi"]})
    elif intent == "clone_reference":
        result["reply"] = raw_reply or _CLONE_REF_REPLY
        result["reference_url"] = ref_url
    elif intent == "edit" and template is not None:
        instr = str(parsed.get("edit_instruction") or "").strip() or message.strip()
        upd_tpl, raw_ch, touched, critic = await _apply_canvas_edit(repo, channel, template, instr, mode, niche_label, request)
        changes = _clean_edit_changes(raw_ch)
        upd_tpl, vis_sum_edit = await _apply_composite_post_edit(
            repo, channel, upd_tpl, template.narration_script, mode,
            _is_truthy(parsed.get("refresh_media")), _is_truthy(parsed.get("resynthesize_audio")), touched, changes, request,
        )
        result.update({"template": upd_tpl.to_dict(), "changes": changes, "touched_slots": touched, "critic": critic})
        if vis_sum_edit is not None:
            result["visual_summary"] = vis_sum_edit
    return result


async def _persist_chat_turn(
    repo: ChannelRepository, channel_id: str, template: ChannelTemplate, message: str, result: dict[str, object],
) -> None:
    tpl_dict = result.get("template")
    raw_dna = tpl_dict.get("template_dna") if isinstance(tpl_dict, dict) else None
    src_dna = raw_dna if isinstance(raw_dna, dict) else (template.template_dna or {})
    next_dna: dict[str, object] = {str(k): v for k, v in src_dna.items()}
    raw_hist = next_dna.get("chat_history")
    hist = [dict(h) for h in raw_hist if isinstance(h, dict)] if isinstance(raw_hist, list) else []
    ts = int(time.time() * 1000)
    user_turn: dict[str, object] = {"id": f"u_{ts}", "role": "user", "text": message}
    dir_turn: dict[str, object] = {"id": f"d_{ts + 1}", "role": "director", "text": str(result.get("reply") or "")}
    if isinstance(result.get("changes"), list) and result["changes"]:
        dir_turn["changes"] = result["changes"]
    if isinstance(result.get("ideas"), list) and result["ideas"]:
        dir_turn["ideas"] = result["ideas"]
    next_dna["chat_history"] = (hist + [user_turn, dir_turn])[-30:]
    updated = await repo.update_template(channel_id, template.id, template_dna=next_dna)
    if updated is not None:
        result["template"] = updated.to_dict()
    else:
        fallback_tpl = dict(tpl_dict) if isinstance(tpl_dict, dict) else template.to_dict()
        fallback_tpl["template_dna"] = next_dna
        result["template"] = fallback_tpl


async def run_studio_director_chat(
    repo: ChannelRepository, channel: Channel, template: ChannelTemplate | None,
    message: str, surface: Literal["hub", "canvas"], history: list[dict[str, str]],
    mode: Literal["balanced", "fast", "deep"], request: Request, cached_live_stats: dict[str, object] | None = None,
) -> dict[str, object]:
    """Mesajı doğrudan aktif LLM'e gönderir; yapısal JSON intent sonucunu uygular."""
    profile = _parse_profile(channel)
    niche_label = str(profile.get("niche_label") or channel.name).strip()
    llm = _resolve_chat_llm(request)
    gemini_key, groq_key = _resolve_env_key("GEMINI_API_KEY"), _resolve_env_key("GROQ_API_KEY")
    if llm is None and not gemini_key and not groq_key:
        return _degraded_response(channel, profile, surface, cached_live_stats)

    prompt = _build_director_prompt(channel, profile, template, message, surface, history, cached_live_stats)
    raw_reply, provider, routed_mode = await execute_routed_chat(
        prompt=prompt, model_mode=_MODE_MAP.get(mode, "auto"),
        detail_level="detailed" if mode == "deep" else "balanced",
        message=message, gemini_key=gemini_key, groq_key=groq_key, local_reply_fn=lambda: "", llm=llm,
    )
    parsed = _extract_json_obj(raw_reply) if routed_mode != "local" else None
    if parsed is None:
        if routed_mode != "local" and raw_reply.strip():
            result: dict[str, object] = {"intent": "chat", "reply": raw_reply.strip()[:1200], "ideas": [], "degraded": False, "provider": provider}
            if template is not None:
                await _persist_chat_turn(repo, channel.id, template, message, result)
            return result
        return _degraded_response(channel, profile, surface, cached_live_stats, provider=provider)
    result = await _finalize_director_result(parsed, repo, channel, template, message, surface, mode, niche_label, provider, request)
    if template is not None:
        await _persist_chat_turn(repo, channel.id, template, message, result)
    return result
