"""Şablon sökümünden kaynağa bağımlı olmayan FormatRecipe çıkarımı ve yeni boş iskelete örneklenmesi."""

from __future__ import annotations

import re

_BEAT_ROLES: tuple[str, ...] = ("hook", "context", "tension", "proof", "twist", "payoff_loop")
_BEAT_LABELS: dict[str, str] = {
    "hook": "Kanca", "context": "Bağlam", "tension": "Gerilim", "proof": "Kanıt", "twist": "Kırılma", "payoff_loop": "Kapanış & Döngü",
}
_DEFAULT_RATIOS: list[float] = [0.22, 0.45, 0.33]
_AUDIO_PROFILE_KEYS: tuple[str, ...] = (
    "duration_sec", "rms_db", "peak_db", "speech_ratio", "estimated_pitch_band", "recommended_voice_style",
)


def _num(val: object, default: float) -> float:
    if isinstance(val, bool):
        return default
    try:
        return float(str(val)) if val is not None else default
    except (TypeError, ValueError):
        return default


def _slot_duration(slot: dict[str, object]) -> float:
    st = _num(slot.get("start_sec"), 0.0)
    en = _num(slot.get("end_sec"), st + 1.0)
    return max(0.5, round(en - st, 2))


def _classify_beat_role(idx: int, total: int, text: str) -> str:
    if idx == 0:
        return "hook"
    if idx == total - 1 and total >= 2:
        return "payoff_loop"
    low = text.lower()
    if "?" in low or any(w in low for w in ("neden", "nasıl", "hata", "risk")):
        return "tension"
    if "%" in low or bool(re.search(r"\d", low)):
        return "proof"
    if any(w in low for w in ("ama", "ancak", "fakat", "aslında", "sürpriz", "gerçek")):
        return "twist"
    pos = idx / max(1, total - 1)
    if pos < 0.35:
        return "context"
    if pos < 0.62:
        return "tension"
    return "proof" if pos < 0.82 else "twist"


def _infer_shot_type(slot: dict[str, object], idx: int) -> str:
    explicit = str(slot.get("shot_type") or "").strip()
    if explicit:
        return explicit
    layout = str(slot.get("layout") or "fullscreen")
    if layout == "split_vertical":
        return "split_comparison"
    if layout == "center_overlay":
        return "overlay_card"
    if idx == 0:
        return "hook_focus"
    return "dynamic_clip" if slot.get("media_type") == "video" else "visual_still"


def _extract_caption_dna(dna: dict[str, object]) -> dict[str, object]:
    sub_raw = dna.get("subtitle_style")
    sub = {str(k): v for k, v in sub_raw.items()} if isinstance(sub_raw, dict) else {}
    return {
        "font": str(dna.get("caption_font") or sub.get("font") or "impact"),
        "size": str(dna.get("caption_size") or sub.get("size") or "xl"),
        "color": str(dna.get("caption_color") or sub.get("color") or "#FFE600"),
        "active_color": str(dna.get("caption_active_color") or sub.get("active_color") or dna.get("caption_color") or "#FFE600"),
        "yPct": int(round(_num(dna.get("detected_caption_y_pct", sub.get("yPct")), 80.0))),
        "bgMode": "outline" if (dna.get("caption_box_mode") or sub.get("bgMode")) == "outline" else "box",
        "words_per_cue": max(0, min(3, int(round(_num(dna.get("words_per_cue", sub.get("words_per_cue")), 1.0))))),
        "uppercase": bool(dna.get("caption_uppercase", sub.get("uppercase", True))),
        "outline_px": int(round(_num(dna.get("caption_outline_px", sub.get("outline_px")), 6.0))),
        "bg_alpha": int(round(_num(dna.get("caption_bg_alpha", sub.get("bg_alpha")), 80.0))),
    }


def _extract_audio_profile(dna: dict[str, object]) -> dict[str, object]:
    raw = dna.get("audio_profile")
    if not isinstance(raw, dict):
        return {}
    return {k: raw[k] for k in _AUDIO_PROFILE_KEYS if k in raw}


def _slot_texts(slots: list[dict[str, object]], narration: str) -> list[str]:
    direct = [str(s.get("subtitle") or "").strip() for s in slots]
    if any(direct) or not narration.strip():
        return direct
    words = narration.split()
    n = max(1, len(slots))
    step = max(1, (len(words) + n - 1) // n)
    return [" ".join(words[i * step : (i + 1) * step]) for i in range(n)]


def build_format_recipe(
    duration_sec: float,
    slots: list[dict[str, object]],
    template_dna: dict[str, object] | None = None,
    narration: str = "",
) -> dict[str, object]:
    """Mevcut sahne ve stil söküm verilerini tek taşınabilir FormatRecipe sözlüğünde toplar."""
    dna = template_dna or {}
    durs = [_slot_duration(s) for s in slots] or [max(3.0, round(duration_sec, 2))]
    total_sec = round(max(sum(durs), _num(duration_sec, sum(durs))), 2)
    cut_ratios = [round(d / max(0.5, total_sec), 4) for d in durs]
    avg_cut = round(total_sec / len(durs), 2)
    texts = _slot_texts(slots, narration) if slots else [narration.strip()]

    beats: list[dict[str, object]] = []
    visual_language: list[dict[str, object]] = []
    for i, ratio in enumerate(cut_ratios):
        txt = texts[i] if i < len(texts) else ""
        slot = slots[i] if i < len(slots) else {}
        role = _classify_beat_role(i, len(cut_ratios), txt)
        beats.append({"role": role, "ratio": ratio, "pattern_meta": {"word_count": len(txt.split()), "has_question": "?" in txt, "has_number": bool(re.search(r"\d", txt))}})
        visual_language.append({
            "shot_type": _infer_shot_type(slot, i),
            "motion": str(slot.get("motionEffect") or ("zoom_in" if i == 0 else "zoom_out")),
            "transition": str(slot.get("transition") or dna.get("dominant_transition") or "cut"),
            "layout": str(slot.get("layout") or "fullscreen"),
        })

    total_words = len(narration.split()) if narration.strip() else sum(len(t.split()) for t in texts)
    wpm = int(round(_num(dna.get("wpm"), 0.0))) or (int(round(total_words / (total_sec / 60.0))) if total_words else 145)
    return {
        "rhythm": {"total_sec": total_sec, "scene_count": len(durs), "avg_cut_sec": avg_cut, "first_cut_sec": round(durs[0], 2), "cut_ratios": cut_ratios},
        "beats": beats, "visual_language": visual_language, "caption_dna": _extract_caption_dna(dna), "audio_profile": _extract_audio_profile(dna),
        "pace": {"wpm": wpm, "words_per_scene": round(total_words / len(durs), 1) if total_words else 0.0, "pacing_label": str(dna.get("pacing_label") or ("Çok Hızlı" if avg_cut <= 1.8 else ("Hızlı" if avg_cut <= 2.6 else "Dengeli")))},
    }


def _dict_items(raw: object) -> list[dict[str, object]]:
    if not isinstance(raw, list):
        return []
    return [{str(k): v for k, v in item.items()} for item in raw if isinstance(item, dict)]


def _normalized_ratios(rhythm: dict[str, object]) -> list[float]:
    raw_ratios = rhythm.get("cut_ratios")
    parsed = [max(0.05, _num(r, 0.0)) for r in raw_ratios] if isinstance(raw_ratios, list) else []
    vals = [v for v in parsed if v > 0] or list(_DEFAULT_RATIOS)
    s = sum(vals)
    return [v / s for v in vals]


def _downsample_recipe_items(
    ratios: list[float], beats: list[dict[str, object]], visuals: list[dict[str, object]], max_scenes: int,
) -> tuple[list[float], list[dict[str, object]], list[dict[str, object]]]:
    n = len(ratios)
    if n <= max_scenes:
        return ratios, beats, visuals
    if max_scenes <= 1:
        return [1.0], beats[:1], visuals[:1]
    idxs = [0] + [round(k * (n - 1) / (max_scenes - 1)) for k in range(1, max_scenes - 1)] + [n - 1]
    sub_r = [ratios[i] for i in idxs]
    s = max(1e-9, sum(sub_r))
    return (
        [r / s for r in sub_r],
        [beats[i] if i < len(beats) else {} for i in idxs],
        [visuals[i] if i < len(visuals) else {} for i in idxs],
    )


def instantiate_recipe(
    recipe: dict[str, object],
    target_duration_sec: float | None = None,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    """Kaynak MP4'e dokunmadan hedef süreye ölçeklenmiş boş sahne iskeleti ve subtitle_style üretir."""
    raw_rhythm = recipe.get("rhythm")
    rhythm = {str(k): v for k, v in raw_rhythm.items()} if isinstance(raw_rhythm, dict) else {}
    base_dur = _num(rhythm.get("total_sec"), 18.0)
    total_sec = round(max(3.0, target_duration_sec if (target_duration_sec is not None and target_duration_sec > 0) else base_dur), 1)
    max_scenes = max(1, int((total_sec + 1e-9) // 0.5))
    ratios, beats, visuals = _downsample_recipe_items(
        _normalized_ratios(rhythm), _dict_items(recipe.get("beats")), _dict_items(recipe.get("visual_language")), max_scenes,
    )

    slots: list[dict[str, object]] = []
    cursor = 0.0
    for idx, ratio in enumerate(ratios):
        is_last = idx == len(ratios) - 1
        st = round(cursor, 1)
        max_en = round(total_sec - 0.5 * (len(ratios) - 1 - idx), 1)
        min_en = round(st + 0.5, 1)
        want_en = round(st + max(0.5, round(total_sec * ratio, 1)), 1)
        en = total_sec if is_last else max(min_en, min(max_en, want_en))
        beat = beats[idx] if idx < len(beats) else {}
        vis = visuals[idx] if idx < len(visuals) else {}
        role = str(beat.get("role") or ("hook" if idx == 0 else ("payoff_loop" if is_last else "context")))
        if role not in _BEAT_LABELS:
            role = _BEAT_ROLES[min(idx, len(_BEAT_ROLES) - 1)]
        transition = str(vis.get("transition") or "cut")
        motion = str(vis.get("motion") or ("zoom_in" if idx == 0 else "zoom_out"))
        layout = str(vis.get("layout") or "fullscreen")
        if layout not in {"fullscreen", "split_vertical", "center_overlay"}:
            layout = "fullscreen"
        slots.append({
            "slot_id": f"slot_{idx + 1}", "label": f"#{idx + 1} {_BEAT_LABELS[role]}", "beat_role": role,
            "media_type": "image", "media_path": "", "media_path_b": "", "reference_frame": "",
            "start_sec": st, "end_sec": en, "layout": layout, "transition": transition, "motionEffect": motion,
            "keepTemplateAudio": True, "fitMode": "cover", "sfx": "none", "sfxVolume": 0.8,
            "mediaOffsetSec": 0.0, "source_start_sec": 0.0, "source_end_sec": 0.0,
            "scale": 100, "cropX": 50, "cropY": 50, "clipSpeed": 1.0, "clipVolume": 100,
            "directive": f"{_BEAT_LABELS[role]} ({round(max(0.5, en - st), 1)}s) • {transition} / {motion}",
            "prompt": "", "subtitle": "",
        })
        cursor = en

    raw_cap = recipe.get("caption_dna")
    cap = {str(k): v for k, v in raw_cap.items()} if isinstance(raw_cap, dict) else {}
    subtitle_style: dict[str, object] = {
        "font": str(cap.get("font") or "impact"),
        "size": str(cap.get("size") or "xl"),
        "color": str(cap.get("color") or "#FFE600"),
        "yPct": int(round(_num(cap.get("yPct"), 80.0))),
        "bgMode": "outline" if cap.get("bgMode") == "outline" else "box",
        "words_per_cue": max(0, min(3, int(round(_num(cap.get("words_per_cue"), 1.0))))),
        "active_color": str(cap.get("active_color") or cap.get("color") or "#FFE600"),
        "uppercase": bool(cap.get("uppercase", True)),
        "outline_px": int(round(_num(cap.get("outline_px"), 6.0))),
        "bg_alpha": int(round(_num(cap.get("bg_alpha"), 80.0))),
        "mask_source_caption": False,
        "mask_mode": "none",
    }
    return slots, subtitle_style
