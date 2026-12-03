"""Veri güdümlü Kanal NLE Kalıp Üreticisi (Shorts temposu, kök uyumu & default_style_dna)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from services.core.hustler.services.preset_copy import scene_subtitle, scene_visual, select_hook, style_mood

if TYPE_CHECKING:
    from services.core.hustler.services.channel_profile import ChannelProfile


@dataclass(frozen=True)
class PresetMeta:
    preset_id: str
    title: str
    duration_factor: float
    fit_tags: tuple[str, ...]
    desc_template: str
    reason_template: str
    category: str
    subtitle_style: str


PRESET_CATALOG: tuple[PresetMeta, ...] = (
    PresetMeta("preset_hormozi_shock", "Hormozi Hızlı Bilgi", 0.85, ("hız", "motivasyon", "veri", "eğitim"),
               "Yüksek tempolu, bold altyazılı, 1.6-2.2s hızlı kesimli mikro şablon.",
               "Kanalınızın tempolu {niche} ve bilgi yoğunluğu odağıyla tam örtüşür.", "Hızlı Bilgi", "hormozi_yellow_caps"),
    PresetMeta("preset_dark_documentary", "Karanlık Belgesel & İnceleme", 1.20, ("gizem", "tarih", "psikoloji", "suç", "bilim", "anlatı"),
               "Merak uyandıran, gizemli ve atmosferik çok sahneli anlatım şablonu.",
               "Kanalınızın {niche} ve {style} derinliğini sinematik gizemle aktarmak için idealdir.", "Belgesel", "cinematic_minimal"),
    PresetMeta("preset_tech_breakdown", "Teknik & Sistem Analizi", 1.15, ("teknoloji", "eğitim", "veri", "bilim"),
               "Adım adım mekanizma çözümlemesi ve görsel tempo odaklı anlatım.",
               "Kanalınızın {niche} verilerini ve analitik mekanizmalarını somutlaştırır.", "Veri & Analiz", "clean_modern"),
    PresetMeta("preset_split_comparison", "Bölünmüş Ekran Zıtlık / Kıyas", 0.95, ("kıyaslama", "finans", "teknoloji", "sağlık", "spor"),
               "İki zıt gerçekliği veya eski/yeni yöntemi hızlı kesimlerle kıyaslayan format.",
               "Kanalınızın {niche} konularındaki zıtlık ve tercihlerini net karşılaştırır.", "Kıyaslama", "bold_contrast"),
    PresetMeta("preset_quiz_challenge", "İnteraktif Soru / Test / Meydan Okuma", 1.00, ("eğitim", "genel kültür", "eğlence"),
               "İzleyiciyi ekrana kilitleyen soru, sayaç ve ters köşe cevap formatı.",
               "Kanalınızın soru-cevap ve etkileşim potansiyelini yükseltir.", "İnteraktif", "karaoke_highlight"),
    PresetMeta("preset_story_loop", "Döngüsel Hikaye & Ters Köşe", 1.05, ("anlatı", "gizem", "psikoloji", "hikaye", "yaşam"),
               "Son karesi ilk saniyesine bağlanan, yüksek tekrar izletme kurgusu.",
               "Kanalınızın {niche} hikayelerini döngüsel merak duygusuyla tekrar izletir.", "Hikaye & Döngü", "story_narrative"),
)

_PRESET_TRANSITIONS: dict[str, list[str]] = {
    "preset_hormozi_shock": ["cut", "whip_left", "cut", "zoom", "cut"],
    "preset_dark_documentary": ["crossfade", "fade_black", "zoom", "crossfade", "fade_black"],
    "preset_split_comparison": ["whip_left", "whip_right", "cut", "whip_left", "whip_right"],
    "preset_quiz_challenge": ["pop", "zoom", "pop", "cut", "pop"],
    "preset_tech_breakdown": ["slide_up", "zoom", "cut", "slide_up", "whip_left"],
    "preset_story_loop": ["loop_seam", "crossfade", "zoom", "cut", "loop_seam"],
}

_PRESET_MOTIONS: dict[str, list[str]] = {
    "preset_hormozi_shock": ["zoom_in", "pulse", "zoom_out"],
    "preset_dark_documentary": ["push_in", "pull_out", "slow_zoom"],
    "preset_split_comparison": ["slide_left", "slide_right", "zoom_in"],
    "preset_quiz_challenge": ["pulse", "zoom_in", "pulse"],
    "preset_tech_breakdown": ["hud_scan", "hud_glow", "push_in"],
    "preset_story_loop": ["parallax", "zoom_in", "parallax"],
}


def _category_preset_bias(preset_id: str, label_lower: str) -> int:
    rules = (
        (("psikoloji", "gizem", "suç"), ("preset_dark_documentary", "preset_story_loop"), ("preset_tech_breakdown", "preset_quiz_challenge"), -35),
        (("finans", "yatırım", "ekonomi"), ("preset_split_comparison", "preset_tech_breakdown", "preset_hormozi_shock"), ("preset_dark_documentary", "preset_quiz_challenge"), -35),
        (("teknoloji", "bilim", "ai", "yazılım"), ("preset_tech_breakdown", "preset_hormozi_shock", "preset_split_comparison"), ("preset_quiz_challenge", "preset_dark_documentary"), -25),
    )
    for kws, pos, neg, neg_pts in rules:
        if any(k in label_lower for k in kws):
            return 35 if preset_id in pos else (neg_pts if preset_id in neg else 0)
    return 0


def _compute_preset_fit(preset: PresetMeta, profile: ChannelProfile) -> int:
    tags = {k.lower() for k in profile.niche_keywords}
    tags.update(part.strip().lower() for part in profile.content_style.split("/") if part.strip())
    tags.update(w for w in profile.niche_label.lower().replace("&", " ").split() if len(w) >= 3)
    overlap = sum(1 for ft in preset.fit_tags if any(ft == t or ft in t or t in ft for t in tags if len(t) >= 2))
    score = 45 + overlap * 18 + _category_preset_bias(preset.preset_id, profile.niche_label.lower())
    return max(15, min(99, score))


def _resolve_roles(preset_id: str, target_dur: float) -> list[str]:
    avg_step = 2.0 if preset_id == "preset_hormozi_shock" else (2.7 if preset_id == "preset_dark_documentary" else 2.4)
    count = max(7, min(14, round(target_dur / avg_step)))
    if preset_id == "preset_split_comparison":
        return ["Kanca", *["Zıtlık A" if i % 2 == 0 else "Zıtlık B" for i in range(count - 2)], "Sonuç & CTA"]
    if preset_id == "preset_quiz_challenge":
        return ["Geri Sayım", *[f"Soru #{i}" for i in range(1, count - 1)], "Cevap & CTA"]
    if preset_id == "preset_tech_breakdown":
        return ["Kanca", *[f"Veri Noktası #{i}" for i in range(1, count - 1)], "Sonuç & CTA"]
    if preset_id == "preset_story_loop":
        return ["Kanca", *[f"Gelişme #{i}" for i in range(1, count - 1)], "Loop Dikişi & CTA"]
    first = "Açılış" if preset_id == "preset_dark_documentary" else "Kanca"
    return [first, *[f"Gelişme #{i}" for i in range(1, count - 1)], "Sonuç & CTA"]


def _build_durations(count: int, target_dur: float) -> list[tuple[float, float]]:
    hook_dur = max(1.6, min(2.0, round(target_dur * 0.08, 1)))
    cta_dur = max(2.0, min(2.6, round(target_dur * 0.10, 1)))
    mid_step = max(2.1, round((target_dur - hook_dur - cta_dur) / max(1, count - 2), 1))
    bounds: list[tuple[float, float]] = []
    cursor = 0.0
    for i in range(count):
        span = hook_dur if i == 0 else (cta_dur if i == count - 1 else mid_step)
        end_t = round(cursor + span, 1)
        bounds.append((round(cursor, 1), end_t))
        cursor = end_t
    return bounds


def _generate_preset_slots(preset_id: str, duration: float, profile: ChannelProfile) -> list[dict[str, object]]:
    roles = _resolve_roles(preset_id, duration)
    bounds = _build_durations(len(roles), duration)
    dna = profile.default_style_dna if isinstance(profile.default_style_dna, dict) else {}
    dna_tr_seq = dna.get("transition_sequence")
    transitions = [str(x) for x in dna_tr_seq] if isinstance(dna_tr_seq, list) and dna_tr_seq else _PRESET_TRANSITIONS[preset_id]
    motions = _PRESET_MOTIONS[preset_id]
    keyword = profile.niche_keywords[0] if profile.niche_keywords else profile.niche_label
    hook, mood = select_hook(profile.niche_label, preset_id), style_mood(profile.content_style)

    slots: list[dict[str, object]] = []
    for i, role in enumerate(roles):
        start_t, end_t = bounds[i]
        seg_dur = round(end_t - start_t, 1)
        layout = "split_vertical" if (preset_id == "preset_split_comparison" and role in ("Zıtlık A", "Zıtlık B")) else (
            "center_overlay" if role.startswith(("Geri Sayım", "Soru #")) else "fullscreen"
        )
        camera, intent = scene_visual(role, i)
        tr = transitions[i % len(transitions)]
        slots.append({
            "slot_id": f"slot_{i + 1}", "label": f"#{i + 1} {role}",
            "media_type": "video" if i % 2 == 0 else "image", "media_path": "",
            "start_sec": start_t, "end_sec": end_t, "layout": layout,
            "transition": tr, "motionEffect": motions[i % len(motions)],
            "keepTemplateAudio": True, "fitMode": "cover", "sfx": "none",
            "subtitle": scene_subtitle(role, hook, keyword, profile.niche_label),
            "directive": f"{role} kadrajı | {profile.niche_label} ({profile.content_style}) | Ton: {profile.tone} | Kitle: {profile.audience} | Süre: {seg_dur}s",
            "prompt": f"{camera}, {intent}, {profile.visual_subject_en}, {mood}, hyperdetailed 8k photography, photorealistic --ar 9:16 --style raw --v 6.0 --c 5 --no text, watermark, letters, blurry",
        })
    return slots


def build_channel_nle_presets(profile: ChannelProfile) -> list[dict[str, object]]:
    """Kanal süresine, nişine ve default_style_dna verisine göre veri güdümlü NLE kalıpları üretir."""
    raw_base = profile.avg_short_duration_sec if profile.avg_short_duration_sec is not None else 26.0
    base_dur = max(18.0, min(42.0, float(raw_base)))
    dna = profile.default_style_dna if isinstance(profile.default_style_dna, dict) else {}
    dna_sub = dna.get("subtitle_style")

    scored = sorted(((_compute_preset_fit(m, profile), m) for m in PRESET_CATALOG), key=lambda x: x[0], reverse=True)
    selected = [item for item in scored if item[0] >= 55][:4]
    if len(selected) < 3:
        used = {m.preset_id for _, m in selected}
        for raw_fit, m in scored:
            if m.preset_id not in used and raw_fit >= 30:
                selected.append((max(66, raw_fit), m))
                used.add(m.preset_id)
            if len(selected) >= 3:
                break

    res: list[dict[str, object]] = []
    for fit_score, meta in selected:
        dur_target = round(max(18.0, min(42.0, base_dur * meta.duration_factor)), 1)
        slots = _generate_preset_slots(meta.preset_id, dur_target, profile)
        actual_dur = round(float(str(slots[-1]["end_sec"])), 1) if slots else dur_target
        res.append({
            "id": meta.preset_id, "title": meta.title, "description": meta.desc_template,
            "category": meta.category, "duration_sec": actual_dur,
            "subtitle_style": dna_sub if isinstance(dna_sub, dict) else meta.subtitle_style,
            "fit_score": max(65, fit_score), "slots": slots,
            "fit_reason": meta.reason_template.format(niche=profile.niche_label, style=profile.content_style),
        })
    return res
