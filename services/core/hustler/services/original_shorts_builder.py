"""Tek tıkla %100 özgün, kanal Stil DNA'lı ve medya havuzlu Shorts üretim motoru."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Optional

import structlog

from services.core.hustler.infrastructure.llm_port import LLMPort
from services.core.hustler.services.channel_nle_presets import build_channel_nle_presets
from services.core.hustler.services.channel_profile import ChannelProfile
from services.core.hustler.services.preset_copy import scene_visual
from services.core.hustler.storage.channels import Channel, ChannelMediaAsset, ChannelRepository

if TYPE_CHECKING:
    from services.core.hustler.api.routes.channel_schemas import OriginalPrototypeRequest

logger = structlog.get_logger()

_THEME_STYLES: dict[str, dict[str, object]] = {
    "hormozi_yellow_caps": {"font": "impact", "size": "xl", "color": "#FFE600", "yPct": 80, "bgMode": "outline", "words_per_cue": 1, "active_color": "#00F0FF", "uppercase": True, "outline_px": 6, "bg_alpha": 80, "mask_source_caption": False},
    "cinematic_minimal": {"font": "serif", "size": "md", "color": "#FFFFFF", "yPct": 82, "bgMode": "outline", "words_per_cue": 2, "active_color": "", "uppercase": False, "outline_px": 4, "bg_alpha": 65, "mask_source_caption": False},
    "bold_contrast": {"font": "pop", "size": "lg", "color": "#00F0FF", "yPct": 74, "bgMode": "box", "words_per_cue": 1, "active_color": "#FFE600", "uppercase": True, "outline_px": 5, "bg_alpha": 85, "mask_source_caption": False},
    "karaoke_highlight": {"font": "pop", "size": "lg", "color": "#00FF66", "yPct": 76, "bgMode": "outline", "words_per_cue": 1, "active_color": "#FFFFFF", "uppercase": True, "outline_px": 6, "bg_alpha": 80, "mask_source_caption": False},
    "clean_modern": {"font": "sans", "size": "md", "color": "#FFFFFF", "yPct": 78, "bgMode": "box", "words_per_cue": 2, "active_color": "#FFE600", "uppercase": False, "outline_px": 4, "bg_alpha": 75, "mask_source_caption": False},
    "story_narrative": {"font": "serif", "size": "lg", "color": "#FFFFFF", "yPct": 75, "bgMode": "outline", "words_per_cue": 2, "active_color": "", "uppercase": False, "outline_px": 5, "bg_alpha": 70, "mask_source_caption": False},
}

_LOCAL_BEAT_TEMPLATES: tuple[tuple[str, str], ...] = (
    ("Kanca", "{angle} herkesin bildiğinden çok farklı işliyor."),
    ("Kurgu Açılışı", "İlk bakışta normal görünen tabloda kritik bir detay gizli."),
    ("Temel Gerçek", "{niche} verileri asıl kırılmanın nedenini net gösteriyor."),
    ("Zıtlık", "Çoğu kişi yüzeydeki sonuca bakarken mekanizmayı kaçırıyor."),
    ("Gizli Mekanizma", "Arka plandaki zincir tam bu noktada yön değiştiriyor."),
    ("Somut Kanıt", "Ölçümler bu etkinin sanılandan kat kat güçlü olduğunu kanıtlıyor."),
    ("Ters Köşe", "Asıl şaşırtıcı kısım ise beklenen etkinin tam tersi yönde çalışması."),
    ("Kırılma Noktası", "Küçük bir değişiklik bütün dengeyi birkaç saniyede çeviriyor."),
    ("Çıkarım", "Bu yüzden eski kalıplar yerine yeni bakış açısı öne çıkıyor."),
    ("Döngü Kapanışı", "Peki sence {niche} içinde en belirleyici adım hangisi? Yorumda paylaş."),
)


def _as_float(val: object, default: float) -> float:
    return float(val) if isinstance(val, (int, float)) else default


def _clean_angle(title: str, hook: str) -> str:
    raw = re.sub(r"https?://\S+|#[^\s#]+", " ", f"{title} {hook}".strip())
    words = [w.strip(".,!?:;\"'()-[]") for w in raw.split() if len(w.strip(".,!?:;\"'()-[]")) >= 2]
    clean = " ".join(words[:7]).strip()
    return clean or "Merak Uyandıran Konu"


def _resolve_dna_config(profile: ChannelProfile, target_duration_sec: Optional[float]) -> tuple[dict[str, object], bool]:
    dna = dict(profile.default_style_dna) if isinstance(profile.default_style_dna, dict) and profile.default_style_dna else {}
    applied = bool(dna)
    presets = build_channel_nle_presets(profile)
    top_preset = presets[0] if presets else {}

    raw_sub = dna.get("subtitle_style") or top_preset.get("subtitle_style") or "hormozi_yellow_caps"
    sub_style = dict(_THEME_STYLES[raw_sub]) if isinstance(raw_sub, str) and raw_sub in _THEME_STYLES else (
        dict(raw_sub) if isinstance(raw_sub, dict) else dict(_THEME_STYLES["hormozi_yellow_caps"])
    )
    sub_style["mask_source_caption"] = False

    avg_cut = max(2.0, min(2.6, _as_float(dna.get("avg_cut_sec"), 2.4)))
    base_dur = target_duration_sec if target_duration_sec is not None else _as_float(top_preset.get("duration_sec"), 26.0)
    total_dur = round(max(22.0, min(32.0, base_dur)), 1)
    raw_tr = dna.get("transition_sequence")
    tr_seq = [str(x) for x in raw_tr if str(x).strip()] if isinstance(raw_tr, list) and raw_tr else ["cut", "zoom", "whip_left", "crossfade"]
    return {
        "subtitle_style": sub_style, "avg_cut_sec": avg_cut, "total_dur": total_dur,
        "transition_sequence": tr_seq, "sfx_pattern": [],
        "pacing_label": str(dna.get("pacing_label") or "Hızlı"), "dominant_transition": str(dna.get("dominant_transition") or tr_seq[0]),
    }, applied


def _ensure_original_title(candidate: str, proto_title: str, angle: str, niche: str) -> str:
    clean = re.sub(r"[*#`]+", "", candidate).strip()
    if clean and clean.casefold() != proto_title.strip().casefold():
        return clean[:90]
    short_angle = " ".join(angle.split()[:4]) or niche
    return f"{niche}: {short_angle} Hakkında Bilinmeyen Gerçek"[:90]


async def _generate_llm_script(
    channel: Channel, profile: ChannelProfile, payload: OriginalPrototypeRequest, angle: str, count: int, llm: Optional[LLMPort]
) -> tuple[str, list[dict[str, str]], str]:
    if llm is None:
        return "", [], "local"
    prompt = (
        f"Kanal: {channel.name}. Niş: {profile.niche_label} ({profile.content_style}). "
        f"Hedef Kitle: {profile.audience}. Ton: {profile.tone}. "
        f"Konsept Açısı (kaynağı ASLA birebir kopyalama, tamamen özgün Türkçe açı yaz): {angle}. "
        f"Tam {count} sahne için SADECE geçerli JSON nesnesi döndür: "
        '{"title": "Özgün Türkçe Shorts Başlığı", "scenes": [{"label": "Kısa Etiket", "subtitle": "Özgün kısa Türkçe seslendirme cümlesi", "visual_prompt": "Vertical 9:16 photorealistic visual prompt --ar 9:16 --no text"}]}.'
    )
    try:
        res = await llm.generate_text(prompt)
        match = re.search(r"\{.*\}", res.text.strip(), re.DOTALL)
        if match:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict) and isinstance(parsed.get("scenes"), list) and len(parsed["scenes"]) >= 4:
                raw_scenes = [
                    {
                        "label": str(it.get("label") or "").strip(),
                        "subtitle": str(it.get("subtitle") or "").replace("*", "").strip(),
                        "visual_prompt": str(it.get("visual_prompt") or "").strip(),
                    }
                    for it in parsed["scenes"] if isinstance(it, dict)
                ]
                if raw_scenes:
                    return str(parsed.get("title") or "").strip(), raw_scenes, "llm"
    except Exception as exc:
        logger.warning("original_shorts_llm_fallback", channel_id=channel.id, error=str(exc))
    return "", [], "local"


def _match_pool_assets(slots: list[dict[str, object]], assets: list[ChannelMediaAsset], angle: str) -> tuple[int, str]:
    broll = [a for a in assets if a.asset_kind in ("broll_video", "broll_image") and a.file_path]
    bgm = next((a.file_path for a in assets if a.asset_kind == "bgm" and a.file_path), "")
    if not broll:
        return 0, bgm
    angle_tokens = {w.lower() for w in re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]{3,}", angle)}
    matched = 0
    for idx, slot in enumerate(slots):
        picked = next(
            (a for a in broll if any(t.lower() in angle_tokens for t in a.tags) and idx % max(1, len(broll)) == broll.index(a) % max(1, len(broll))),
            broll[idx % len(broll)],
        )
        slot["media_path"] = picked.file_path
        slot["media_type"] = "video" if picked.asset_kind == "broll_video" else "image"
        matched += 1
    return matched, bgm


def _build_original_slots(
    count: int, total_dur: float, cfg: dict[str, object], profile: ChannelProfile, angle: str, llm_scenes: list[dict[str, str]]
) -> tuple[list[dict[str, object]], str, list[dict[str, object]]]:
    step = round(total_dur / count, 1)
    tr_seq = cfg["transition_sequence"] if isinstance(cfg["transition_sequence"], list) else ["cut"]
    slots: list[dict[str, object]] = []
    cues: list[dict[str, object]] = []
    sentences: list[str] = []
    cursor = 0.0
    for i in range(count):
        start_t = round(cursor, 1)
        end_t = round(total_dur, 1) if i == count - 1 else round(max(start_t + 0.8, cursor + step), 1)
        cursor = end_t
        beat_lbl, beat_tpl = _LOCAL_BEAT_TEMPLATES[i % len(_LOCAL_BEAT_TEMPLATES)]
        ai_item = llm_scenes[i] if i < len(llm_scenes) else {}
        lbl = ai_item.get("label") or beat_lbl
        sub = ai_item.get("subtitle") or beat_tpl.format(angle=angle, niche=profile.niche_label)
        cam, intent = scene_visual(lbl, i)
        prompt = ai_item.get("visual_prompt") or f"{cam}, {intent}, {profile.visual_subject_en}, {profile.niche_label}, hyperdetailed 8k --ar 9:16 --no text, watermark"
        sentences.append(sub)
        slots.append({
            "slot_id": f"slot_{i + 1}", "label": f"#{i + 1} {lbl}",
            "media_type": "image" if i % 2 else "video", "media_path": "",
            "start_sec": start_t, "end_sec": end_t, "layout": "fullscreen",
            "transition": str(tr_seq[i % len(tr_seq)]),
            "motionEffect": ("zoom_in", "pulse", "zoom_out")[i % 3],
            "keepTemplateAudio": False, "fitMode": "cover",
            "sfx": "none",
            "subtitle": sub,
            "directive": f"{lbl} | {profile.niche_label} ({profile.tone})",
            "prompt": prompt,
        })
        cues.append({"index": i + 1, "start_sec": start_t, "end_sec": end_t, "text": sub})
    return slots, " ".join(sentences), cues


async def create_original_shorts_template(
    repo: ChannelRepository,
    channel: Channel,
    profile: ChannelProfile,
    payload: OriginalPrototypeRequest,
    llm: Optional[LLMPort] = None,
) -> dict[str, object]:
    """Dış prototipten yalnızca konsept açısını alarak %100 özgün Shorts şablonu üretir."""
    cfg, applied_dna = _resolve_dna_config(profile, payload.target_duration_sec)
    total_dur = float(str(cfg["total_dur"]))
    avg_cut = float(str(cfg["avg_cut_sec"]))
    scene_count = max(8, min(13, round(total_dur / avg_cut)))
    angle = _clean_angle(payload.prototype_title, payload.prototype_hook)

    llm_title, llm_scenes, ai_mode = await _generate_llm_script(channel, profile, payload, angle, scene_count, llm)
    final_title = _ensure_original_title(llm_title, payload.prototype_title, angle, profile.niche_label)
    slots, narration, cues = _build_original_slots(scene_count, total_dur, cfg, profile, angle, llm_scenes)
    actual_dur = float(str(slots[-1]["end_sec"])) if slots else total_dur

    assets = await repo.list_media_assets(channel.id)
    matched_count, bgm_path = _match_pool_assets(slots, assets, angle)
    sub_style = cfg["subtitle_style"] if isinstance(cfg["subtitle_style"], dict) else dict(_THEME_STYLES["hormozi_yellow_caps"])

    dna_meta: dict[str, object] = {
        "avg_cut_sec": avg_cut, "cuts_count": len(slots), "dominant_transition": cfg["dominant_transition"],
        "transition_sequence": cfg["transition_sequence"], "dominant_sfx": "none", "sfx_sequence": [], "sfx_pattern": [],
        "pacing_label": cfg["pacing_label"], "has_burned_captions": False, "original_concept_angle": angle,
    }
    tpl = await repo.create_template(
        channel_id=channel.id, title=final_title, base_video_path="", duration_sec=actual_dur,
        slots=slots, narration_script=narration, mode="broll", subtitle_style=sub_style,
        has_original_audio=False, auto_ducking=True, bgm_path=bgm_path, template_dna=dna_meta,
    )
    saved = await repo.update_template(channel.id, tpl.id, subtitle_cues=cues) or tpl
    return {"template": saved.to_dict(), "applied_channel_dna": applied_dna, "pool_matched_slots": matched_count, "ai_mode": ai_mode}
