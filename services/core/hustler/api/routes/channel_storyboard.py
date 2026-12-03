from __future__ import annotations

from dataclasses import asdict
import json
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
import structlog

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_media import (
    build_template_cues,
    get_or_build_channel_profile,
)
from services.core.hustler.api.routes.channel_schemas import (
    _VALID_LAYOUTS,
    SlotImageGenerateRequest,
    SlotRegenerateRequest,
    TemplateAnalyzeRequest,
    get_channel_repo,
)
from services.core.hustler.generators.timeline_compiler import clamp_crop_x
from services.core.hustler.services.channel_profile import ChannelProfile
from services.core.hustler.services.slot_image_generator import generate_slot_image_gemini

logger = structlog.get_logger()
router = APIRouter(dependencies=[Depends(verify_token)])

SHOT_SPECS: tuple[tuple[str, str], ...] = (
    ("Extreme close-up vertical 9:16 macro shot, dramatic low-key rim lighting, high-contrast visual hook", "shocking opening macro detail locking viewer attention in first 2 seconds"),
    ("Medium eye-level vertical 9:16 shot, tense atmospheric shadows, cold cinematic color grading", "hidden tension and problematic reality revealed in the environment"),
    ("Overhead flat-lay vertical 9:16 composition, glowing holographic data lines and precision details", "undeniable analytical evidence and sharp geometric visual proof"),
    ("Split-lighting vertical 9:16 frame, stark contrast between old and modern elements, deep shadows", "side-by-side paradigm shift between outdated method and new reality"),
    ("35mm dynamic dolly-in vertical 9:16 shot, exposed intricate internal mechanism, volumetric light beams", "core internal mechanism operating in razor-sharp micro detail"),
    ("Dutch-angle dramatic vertical 9:16 perspective, unexpected reveal in foreground, neon accent rim light", "plot twist visual counter-evidence breaking conventional expectations"),
    ("Wide low-angle hero vertical 9:16 shot, intense golden and cyan volumetric lighting, maximum visual impact", "climactic turning point with epic scale and dramatic illumination"),
    ("Symmetrical golden-ratio vertical 9:16 studio frame, clean minimalist depth of field, razor-sharp focus", "resolved master composition leaving a lasting impression for loop transition"),
)

STORY_BEATS: tuple[tuple[str, str], ...] = (
    ("Kanca: Alışılmışı Kıran Görsel Şok", "Dikey 9:16 yakın plan, 1.3x hızlı yaklaşma, yüksek kontrast sinematik aydınlatma"),
    ("Gizli Problem & Agitasyon", "Göz seviyesi sabit kadraj, hafif titreşim efekti, perde arkasındaki gerilimi vurgulayan soğuk palet"),
    ("Şok Edici İstatistik / Veri", "Hızlı kesme, 9:16 veri katmanı, parlayan optik çizgiler ve somut kanıt gösterimi"),
    ("Zıtlık Karşılaştırması", "Dikey bölünmüş kompozisyon, eski yöntem ile yeni gerçeklik arasındaki çarpıcı kontrast"),
    ("Mekanizma Analizi", "Makro yakın plan, iç mekanizmaya odaklanan dinamik kaydırma (dolly-in), teknik mikro detay"),
    ("Ters Köşe Kanıtı", "Hızlı geçiş (whip pan), izleyicinin ezberini bozan beklenmedik görsel kanıt karesi"),
    ("Zirve Noktası (Climax)", "Kurgunun en yüksek görsel enerjisi, dramatik ışık patlaması ve merkezi odaklanma"),
    ("Çözüm & Büyük Çıkarım", "Merkezi altın oran yerleşimi, sade ve güçlü stüdyo ışığı, akılda kalıcı kompozisyon"),
    ("Tutunma Döngüsü (Loop)", "Videonun açılış karesine bağlanan döngüsel hareket, tekrar izletmeyi maksimize eden ritim"),
    ("Kapanış & Yorum Çağrısı", "Son sahne, izleyiciyi doğrudan soruyla yorum yazmaya iten net kapanış kadrajı"),
)


def _split_topic_hook(topic: str) -> tuple[str, str]:
    for sep in (" — ", " - "):
        if sep in topic:
            left, right = topic.split(sep, 1)
            return left.strip() or topic.strip(), right.strip()
    return topic.strip(), ""


_SCRIPT_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_SCRIPT_TAG_RE = re.compile(r"#[^\s#]+")
_SCRIPT_PARENS_RE = re.compile(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}")
_SCRIPT_NOISE_RE = re.compile(r"[|•—–]+")

_SHORT_TURKISH_BEATS: tuple[str, ...] = (
    "Arka plandaki mekanizma bambaşka çalışıyor.",
    "İlk bakışta kimse bunu fark etmiyor.",
    "Yeni veriler tüm ezberleri bozuyor.",
    "Eski yöntemler artık sonuç vermiyor.",
    "Asıl kırılma tam bu noktada başlıyor.",
    "Gizli detay bütün tabloyu değiştiriyor.",
    "Farkı yaratan tek kritik adım budur.",
    "Doğru strateji hızla öne geçiriyor.",
    "Küçük işaretler büyük sonucu haber veriyor.",
    "İstatistikler beklenmedik bir yön gösteriyor.",
    "Buradaki zıtlık her şeyi özetliyor.",
    "Dengeleri değiştiren eşik şimdi aşılıyor.",
    "Doğru parçalar yerine tam oturuyor.",
    "Açılış anı tüm hikayeyi bağlıyor.",
)

_LLM_ERROR_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("429", "quota", "rate", "resource_exhausted"), "Kota/429"),
    (("401", "403", "api_key", "api key", "invalid key", "permission"), "API Anahtarı"),
    (("timeout", "timed out", "deadline"), "Zaman Aşımı"),
    (("connect", "network", "dns", "ssl", "unreachable"), "Bağlantı"),
)


def _clean_topic_for_script(topic: str) -> str:
    """Konudan #hashtag, URL ve parantez gürültüsünü temizler (<=65 karakter)."""
    raw = _SCRIPT_TAG_RE.sub(" ", _SCRIPT_URL_RE.sub(" ", topic))
    cleaned = _SCRIPT_NOISE_RE.sub(" ", _SCRIPT_PARENS_RE.sub(" ", raw))
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:-")
    if not cleaned:
        cleaned = re.sub(r"\s+", " ", _SCRIPT_NOISE_RE.sub(" ", raw).translate(str.maketrans("()[]{}", "      "))).strip(" ,.;:-")
    if not cleaned:
        return "Bu konu"
    if len(cleaned) <= 65:
        return cleaned
    return (cleaned[:65].rsplit(" ", 1)[0] or cleaned[:65]).strip(" ,.;:-") or "Bu konu"


def _trim_words_to_budget(sentence: str, budget: int) -> str:
    words = sentence.split()
    if len(words) <= budget:
        return sentence
    clipped = " ".join(words[: max(2, budget)]).rstrip(",;:")
    return clipped if clipped.endswith((".", "!", "?")) else f"{clipped}."


def _summarize_llm_error(exc: Exception) -> str:
    detail = f"{type(exc).__name__} {exc}".lower()
    for tokens, label in _LLM_ERROR_RULES:
        if any(tok in detail for tok in tokens):
            return label
    return "Servis Hatası"


def _slot_subtitle_by_role(
    idx: int,
    main_topic: str,
    hook_hint: str,
    niche: str,
    style: str,
    seg_dur: float = 3.0,
    total_slots: int = 10,
) -> str:
    _ = hook_hint, niche, style
    clean_topic = _clean_topic_for_script(main_topic)
    if idx == 0:
        hook_budget = max(4, int(round(seg_dur * 2.5)))
        hook_head = _trim_words_to_budget(clean_topic, max(2, min(5, hook_budget - 3))).rstrip(".!?")
        return _trim_words_to_budget(f"{hook_head} hakkında gizlenen kritik gerçek.", hook_budget)
    if total_slots > 1 and idx == total_slots - 1:
        cta_budget = max(3, int(round(seg_dur * 2.4)))
        cta_head = _trim_words_to_budget(clean_topic, max(2, min(4, cta_budget - 4))).rstrip(".!?")
        return _trim_words_to_budget(f"{cta_head} sence nereye gidiyor? Yorumda yaz.", cta_budget)
    mid_budget = max(3, int(round(seg_dur * 2.2)))
    beat = _SHORT_TURKISH_BEATS[(idx - 1) % len(_SHORT_TURKISH_BEATS)]
    return _trim_words_to_budget(beat, mid_budget)


def _build_slot_content(
    idx: int, role_label: str, base_directive: str, seg_dur: float,
    main_topic: str, hook_hint: str, profile: ChannelProfile, instruction: str = "", total_slots: int = 10,
) -> tuple[str, str, str]:
    clean_topic = _clean_topic_for_script(main_topic)
    target_words = max(3, int(round(seg_dur * 2.2)))
    niche, style = profile.niche_label, profile.content_style
    sub = _slot_subtitle_by_role(idx, clean_topic, hook_hint, niche, style, seg_dur=seg_dur, total_slots=total_slots)
    directive = f"{base_directive} | Süre: {seg_dur:.1f}s (~{target_words} kelime) | Niş: {niche} ({style})"
    if instruction.strip():
        directive = f"{directive} | Not: {instruction.strip()}"
        sub = f"{sub} ({instruction.strip()})"
    cam_spec, action_focus = SHOT_SPECS[idx % len(SHOT_SPECS)]
    prompt = (
        f"{cam_spec}, {profile.visual_subject_en} illustrating {clean_topic}, scene {idx + 1} ({role_label}): "
        f"{action_focus}, {niche} visual context, hyperdetailed 8k commercial photography, photorealistic "
        "--ar 9:16 --style raw --v 6.0 --no text, watermark, letters, typography, blurry, lowres"
    )
    return sub, directive, prompt


def _resolve_slot_timing_and_label(
    idx: int, count: int, dur: float, step: float, cursor: float, prev: dict[str, object], preserve: bool,
) -> tuple[float, float, str, str]:
    default_label, base_directive = STORY_BEATS[idx % len(STORY_BEATS)]
    if preserve:
        start_t = float(str(prev.get("start_sec", round(cursor, 1))))
        end_t = float(str(prev.get("end_sec", round(min(dur, cursor + step), 1) if idx < count - 1 else dur)))
        raw_lbl = str(prev.get("label") or f"#{idx + 1} {default_label}").strip()
        clean_role = re.sub(r"^#\d+\s*", "", raw_lbl).strip() or default_label
        full_label = raw_lbl if raw_lbl.startswith("#") else f"#{idx + 1} {clean_role}"
    else:
        start_t = round(cursor, 1)
        end_t = round(min(dur, cursor + step), 1) if idx < count - 1 else dur
        full_label = f"#{idx + 1} {default_label}"
    return start_t, max(round(start_t + 0.5, 1), end_t), full_label, base_directive


def _generate_mathematical_storyboard(
    profile: ChannelProfile, topic: str, duration_sec: float,
    slot_count: Optional[int] = None, tone: str = "energetic",
    existing_slots: Optional[list[dict[str, object]]] = None,
) -> tuple[list[dict[str, object]], str, list[dict[str, object]], str, str, str]:
    dur = round(max(6.0, duration_sec), 1)
    preserve = bool(slot_count is None and existing_slots and len(existing_slots) > 0)
    base_list = list(existing_slots or [])
    count = len(base_list) if preserve else max(4, min(16, slot_count if slot_count is not None else 10))
    step = round(dur / count, 1)
    main_topic, hook_hint = _split_topic_hook(topic)
    viral_formula = "Alışılmışı Kıran Kanca (0-2s) -> Şok Edici Gerçek -> Mikro Kanıtlar -> Çözüm & Yorum Tetikleyici"
    pacing_cadence = f"~{round(dur / count, 1)}s/kesim ({count} Sahne, {tone})"

    slots: list[dict[str, object]] = []
    cues: list[dict[str, object]] = []
    parts: list[str] = []
    cursor = 0.0
    for i in range(count):
        prev = base_list[i] if preserve else {}
        prev_media = base_list[i] if i < len(base_list) else {}
        start_t, end_safe, full_label, base_directive = _resolve_slot_timing_and_label(i, count, dur, step, cursor, prev, preserve)
        cursor = end_safe
        seg_dur = max(0.5, round(end_safe - start_t, 1))
        sent, directive, prompt = _build_slot_content(
            i, re.sub(r"^#\d+\s*", "", full_label).strip(), base_directive, seg_dur, main_topic, hook_hint, profile, total_slots=count,
        )
        parts.append(sent)
        slots.append({
            "slot_id": str(prev.get("slot_id") or prev_media.get("slot_id") or f"slot_{i + 1}"), "label": full_label,
            "media_type": str(prev_media.get("media_type") or ("image" if i % 3 != 1 else "video")),
            "media_path": str(prev_media.get("media_path") or ""), "media_type_b": str(prev_media.get("media_type_b") or "image"),
            "media_path_b": str(prev_media.get("media_path_b") or ""),
            "reference_frame": str(prev_media.get("reference_frame") or ""),
            "start_sec": start_t, "end_sec": end_safe,
            "layout": str(prev.get("layout")) if prev.get("layout") in _VALID_LAYOUTS else "fullscreen",
            "transition": str(prev.get("transition") or ("zoom", "crossfade", "whip", "cut")[i % 4]),
            "motionEffect": str(prev.get("motionEffect") or ("zoom_in", "zoom_out", "pulse")[i % 3]),
            "keepTemplateAudio": bool(prev.get("keepTemplateAudio", True)),
            "fitMode": str(prev.get("fitMode") or "cover"),
            "cropX": clamp_crop_x(prev_media.get("cropX", prev.get("cropX", 50))),
            "sfx": "none",
            "sfxVolume": float(str(prev.get("sfxVolume", 0.8))),
            "mediaOffsetSec": float(str(prev.get("mediaOffsetSec", 0.0))),
            "prompt": prompt, "directive": directive, "subtitle": sent,
        })
        cues.append({"index": i + 1, "start_sec": start_t, "end_sec": end_safe, "text": sent})
    return slots, " ".join(parts), cues, profile.audience, viral_formula, pacing_cadence


def _apply_llm_json_items(parsed: list[object], slots: list[dict[str, object]]) -> tuple[list[dict[str, object]], str, list[dict[str, object]]]:
    cues: list[dict[str, object]] = []
    parts: list[str] = []
    for i, slot in enumerate(slots):
        raw_item = parsed[i] if i < len(parsed) else None
        item: dict[str, object] = raw_item if isinstance(raw_item, dict) else {}
        sub = str(item.get("subtitle") or slot.get("subtitle") or "").replace("*", "").strip()
        direc = str(item.get("directive") or slot.get("directive") or "").replace("*", "").strip()
        prm = str(item.get("prompt") or slot.get("prompt") or "").strip()
        if prm and "--ar 9:16" not in prm:
            prm = f"{prm} --ar 9:16 --style raw --v 6.0 --no text, letters"
        slot["subtitle"], slot["directive"], slot["prompt"] = sub, direc, prm
        parts.append(sub)
        cues.append({"index": i + 1, "start_sec": float(str(slot.get("start_sec", 0.0))), "end_sec": float(str(slot.get("end_sec", 1.0))), "text": sub})
    return slots, " ".join(parts), cues


def _apply_llm_response_to_slots(raw_text: str, slots: list[dict[str, object]], dur: float) -> tuple[list[dict[str, object]], str, list[dict[str, object]]]:
    cleaned = raw_text.strip()
    match = re.search(r"\[.*\]", cleaned, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, list) and len(parsed) > 0:
                return _apply_llm_json_items(parsed, slots)
        except Exception as e:
            logger.warning("storyboard_json_parse_fallback", error=str(e))
    plain = cleaned.replace("*", "").strip()
    cues = build_template_cues(plain, dur)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", plain) if s.strip()]
    for i, slot in enumerate(slots):
        if i < len(sentences):
            slot["subtitle"] = sentences[i]
    return slots, plain, cues


@router.post("/channels/{channel_id}/templates/{template_id}/analyze")
async def analyze_channel_template(channel_id: str, template_id: str, payload: TemplateAnalyzeRequest, request: Request) -> dict[str, object]:
    import services.core.hustler.api.routes.channels as ch_routes

    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    tpl = await ch_routes._ensure_template(repo, channel_id, template_id, title=payload.topic or "Serbest Kurgu")
    if channel is None or tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kanal veya şablon bulunamadı")

    profile = await get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    topic = payload.topic.strip() or tpl.title
    slots, narration, cues, target_aud, viral_form, pacing = _generate_mathematical_storyboard(
        profile=profile, topic=topic, duration_sec=tpl.duration_sec,
        slot_count=payload.slot_count, tone=payload.tone, existing_slots=tpl.slots,
    )

    ai_mode, ai_notice = "fallback", "Yapay zeka anahtarı bağlı değil, kurgu taslak modunda üretildi."
    llm = ch_routes._resolve_chat_llm(request)
    if llm is not None:
        scene_specs = [
            f"({i + 1}, {s.get('label')}, {round(float(str(s.get('end_sec', 1.0))) - float(str(s.get('start_sec', 0.0))), 1)}s, "
            f"~{max(4, int(round((float(str(s.get('end_sec', 1.0))) - float(str(s.get('start_sec', 0.0)))) * 2.4)))} kelime)"
            for i, s in enumerate(slots)
        ]
        titles_ctx = f"Referans Başlıklar: {', '.join(profile.top_titles[:4])}. " if profile.top_titles else ""
        prompt_req = (
            f"Kanal: {channel.name}. Niş: {profile.niche_label} ({profile.content_style}). "
            f"Hedef Kitle: {profile.audience}. Ton: {profile.tone or payload.tone}. {titles_ctx}"
            f"Konu: {topic}. Sahneler: {'; '.join(scene_specs)}. "
            "Yıldız (*) veya emoji kullanmadan, her sahne için "
            '{"subtitle": "Türkçe seslendirme cümlesi", "directive": "Türkçe kamera/kurgu direktifi", '
            '"prompt": "Detailed English 9:16 visual generation prompt ending with --ar 9:16 --style raw --v 6.0 --no text, letters"} '
            f"formatında {len(slots)} elemanlı bir JSON dizisi ([...]) döndür."
        )
        try:
            res = await llm.generate_text(prompt_req)
            if res.text.strip():
                slots, narration, cues = _apply_llm_response_to_slots(res.text, slots, tpl.duration_sec)
                ai_mode, ai_notice = "llm", "Yapay zeka kurgu motoru ile üretildi."
        except Exception as e:
            logger.warning("storyboard_llm_failed", error=str(e), channel_id=channel_id)
            ai_mode = "llm_failed"
            ai_notice = f"Yapay zeka yanıt veremedi ({_summarize_llm_error(e)}), temiz taslak kurguya dönüldü."

    updated = await repo.update_template(channel_id, template_id, slots=slots, narration_script=narration, subtitle_cues=cues)
    return {
        "template": (updated or tpl).to_dict(), "narration_script": narration, "subtitle_cues": cues,
        "target_audience": target_aud, "viral_formula": viral_form, "pacing_cadence": pacing,
        "ai_mode": ai_mode, "ai_notice": ai_notice,
    }


@router.post("/channels/{channel_id}/templates/{template_id}/regenerate-slot")
async def regenerate_template_slot(channel_id: str, template_id: str, payload: SlotRegenerateRequest, request: Request) -> dict[str, object]:
    import services.core.hustler.api.routes.channels as ch_routes

    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    tpl = await ch_routes._ensure_template(repo, channel_id, template_id, title=payload.topic or "Serbest Kurgu")
    if channel is None or tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kanal veya şablon bulunamadı")
    slots = [dict(s) for s in tpl.slots]
    if not slots:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Şablonda sahne bulunamadı")

    profile = await get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    idx = max(0, min(len(slots) - 1, payload.slot_index))
    target_slot = slots[idx]
    topic = payload.topic.strip() or tpl.title
    main_topic, hook_hint = _split_topic_hook(topic)
    start_t = float(str(target_slot.get("start_sec", 0.0)))
    end_t = float(str(target_slot.get("end_sec", start_t + 2.5)))
    seg_dur = max(0.5, round(end_t - start_t, 1))
    role_clean = re.sub(r"^#\d+\s*", "", str(target_slot.get("label") or f"Sahne {idx + 1}")).strip()
    _, base_directive = STORY_BEATS[(idx + 3) % len(STORY_BEATS)]

    sub, direc, prm = _build_slot_content(
        idx + 3, role_clean, base_directive, seg_dur, main_topic, hook_hint, profile, payload.instruction, total_slots=len(slots),
    )
    ai_mode, ai_notice = "fallback", "Yapay zeka anahtarı bağlı değil, sahne taslak modunda yenilendi."
    llm = ch_routes._resolve_chat_llm(request)
    if llm is not None:
        try:
            titles_ref = f"Referans: {profile.top_titles[0]}. " if profile.top_titles else ""
            res = await llm.generate_text(
                f"Kanal: {channel.name}. Niş: {profile.niche_label} ({profile.content_style}). {titles_ref}"
                f"Konu: {topic}. Sahne #{idx + 1} ({role_clean}, {seg_dur}s). "
                f"Kullanıcı revize notu: {payload.instruction or 'Daha vurucu ve özgün yap'}. "
                'Yıldız (*) veya emoji olmadan tek elemanlı JSON dizisi döndür: '
                '[{"subtitle": "Türkçe seslendirme", "directive": "Türkçe kamera/kurgu", '
                '"prompt": "English 9:16 prompt --ar 9:16 --style raw --v 6.0 --no text, letters"}]'
            )
            single_slots, _, _ = _apply_llm_response_to_slots(res.text, [dict(target_slot)], seg_dur)
            sub = str(single_slots[0].get("subtitle") or sub)
            direc = str(single_slots[0].get("directive") or direc)
            prm = str(single_slots[0].get("prompt") or prm)
            ai_mode, ai_notice = "llm", "Sahne yapay zeka ile başarıyla yenilendi."
        except Exception as e:
            logger.warning("regenerate_slot_llm_failed", error=str(e), channel_id=channel_id, slot_idx=idx)
            ai_mode = "llm_failed"
            ai_notice = f"Yapay zeka yanıt veremedi ({_summarize_llm_error(e)}), temiz taslak sahneye dönüldü."

    target_slot["subtitle"], target_slot["directive"], target_slot["prompt"] = sub, direc, prm
    slots[idx] = target_slot
    cues = [{"index": i + 1, "start_sec": float(str(s.get("start_sec", 0.0))), "end_sec": float(str(s.get("end_sec", 1.0))), "text": str(s.get("subtitle") or "")} for i, s in enumerate(slots)]
    narration = " ".join(str(s.get("subtitle") or "") for s in slots if str(s.get("subtitle") or "").strip())
    updated = await repo.update_template(channel_id, template_id, slots=slots, narration_script=narration, subtitle_cues=cues)
    return {"template": (updated or tpl).to_dict(), "slot_index": idx, "slot": target_slot, "ai_mode": ai_mode, "ai_notice": ai_notice}


@router.post("/channels/{channel_id}/templates/{template_id}/generate-slot-image")
async def generate_template_slot_image(
    channel_id: str, template_id: str, payload: SlotImageGenerateRequest, request: Request
) -> dict[str, object]:
    """Sahne AI promptundan tek tıkla 9:16 görsel üretip slota ve havuza bağlar."""
    import services.core.hustler.api.routes.channels as ch_routes

    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    tpl = await ch_routes._ensure_template(repo, channel_id, template_id, title="Serbest Kurgu")
    if channel is None or tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Kanal veya şablon bulunamadı")
    slots = [dict(s) for s in tpl.slots]
    if not slots or payload.slot_index < 0 or payload.slot_index >= len(slots):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Geçersiz sahne indeksi")

    idx = payload.slot_index
    target_slot = slots[idx]
    slot_id = str(target_slot.get("slot_id") or f"slot_{idx + 1}")
    prompt_text = (payload.prompt.strip() or str(target_slot.get("prompt") or target_slot.get("subtitle") or tpl.title)).strip()
    try:
        rel_path, used_model = await generate_slot_image_gemini(channel_id, slot_id, prompt_text)
    except (RuntimeError, ValueError, OSError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    if payload.zone == "b":
        target_slot["media_path_b"], target_slot["media_type_b"] = rel_path, "image"
    else:
        target_slot["media_path"], target_slot["media_type"] = rel_path, "image"
    if payload.prompt.strip():
        target_slot["prompt"] = payload.prompt.strip()
    slots[idx] = target_slot
    updated = await repo.update_template(channel_id, template_id, slots=slots)

    asset_dict: Optional[dict[str, object]] = None
    if payload.save_to_pool:
        lbl = f"AI {str(target_slot.get('label') or slot_id)}".strip()[:80]
        asset = await repo.add_media_asset(
            channel_id=channel_id, asset_kind="broll_image", label=lbl,
            file_path=rel_path, tags=["ai", "9:16"], duration_sec=0.0, has_audio=False,
        )
        asset_dict = asdict(asset)
    return {
        "template": (updated or tpl).to_dict(),
        "slot_index": idx,
        "image_path": rel_path,
        "asset": asset_dict,
        "model": used_model,
    }
