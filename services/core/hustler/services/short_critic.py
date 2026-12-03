"""6 eksenli Shorts taslak Eleştirmen motoru (K5 Rubriği)."""

from __future__ import annotations

import re

_HOOK_CUES = frozenset({
    "neden", "nasıl", "aslında", "gizli", "farklı", "kimse",
    "sırrı", "gerçek", "hiç", "değil", "ama", "şaşırtıcı", "ilk",
})
_LOOP_CUES = frozenset({"döngü", "kısaca", "kısacası", "sonuç", "başta", "işte", "yüzden", "tam"})


def _slot_span(slot: dict[str, object]) -> float:
    try:
        st = float(str(slot.get("start_sec") or 0.0))
        en = float(str(slot.get("end_sec") or 4.0))
        return max(0.4, round(en - st, 2))
    except (TypeError, ValueError):
        return 4.0


def _words(text: str) -> list[str]:
    return re.findall(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]+", (text or "").lower())


def _score_hook(slots: list[dict[str, object]], narration: str) -> tuple[int, list[str]]:
    issues: list[str] = []
    first_sub = str(slots[0].get("subtitle") or "") if slots else ""
    lead_raw = first_sub.strip() or (narration or "").strip()
    first_sent = re.split(r"[.!?]+", lead_raw)[0].strip()
    wc = len(first_sent.split())
    span = _slot_span(slots[0]) if slots else 4.0

    score = 100
    if wc == 0:
        return 30, ["Kanca cümlesi boş."]
    if wc > 12:
        score -= 22
        issues.append(f"Kanca cümlesi uzun ({wc} kelime > 12).")
    if span > 3.5:
        score -= 15
        issues.append(f"İlk sahne süresi uzun ({span}s > 3.5s).")
    has_cue = "?" in lead_raw or "!" in lead_raw or bool(re.search(r"\d", lead_raw)) or bool(set(_words(lead_raw)) & _HOOK_CUES)
    if not has_cue:
        score -= 18
        issues.append("Kancada merak, soru veya zıtlık unsuru zayıf.")
    return max(0, min(100, score)), issues


def _target_wpm(recipe: dict[str, object] | None) -> float:
    if not isinstance(recipe, dict):
        return 150.0
    pace = recipe.get("pace")
    if isinstance(pace, dict) and pace.get("wpm"):
        try:
            return float(str(pace["wpm"]))
        except (TypeError, ValueError):
            return 150.0
    return 150.0


def _score_pacing(slots: list[dict[str, object]], narration: str, recipe: dict[str, object] | None) -> tuple[int, list[str]]:
    issues: list[str] = []
    if not slots:
        return 40, ["Sahne slotu bulunmuyor."]
    total_dur = max(1.0, sum(_slot_span(s) for s in slots))
    wc = len((narration or "").split())
    if wc < 6:
        return 45, ["Seslendirme metni çok kısa."]
    wpm = (wc * 60.0) / total_dur
    diff = abs(wpm - _target_wpm(recipe))
    score = 100
    if diff > 45:
        score -= 25
        issues.append(f"Konuşma temposu reçete hedefinden sapıyor ({round(wpm)} WPM).")
    elif diff > 25:
        score -= 10
    balanced = sum(1 for s in slots if 1.5 <= _slot_span(s) <= 4.5)
    if balanced / len(slots) < 0.6:
        score -= 15
        issues.append("Sahne süreleri 1.5–4.5s dengesinin dışında.")
    return max(0, min(100, score)), issues


def _find_source_streak(slots: list[dict[str, object]]) -> str:
    streak, prev_src = 0, ""
    for s in slots:
        src = str(s.get("visual_source") or "").strip()
        streak = streak + 1 if src and src == prev_src else (1 if src else 0)
        prev_src = src
        if streak > 2:
            return src
    return ""


def _score_visual_relevance(slots: list[dict[str, object]], visual_summary: dict[str, int] | None) -> tuple[int, list[str]]:
    _ = visual_summary
    if not slots:
        return 0, ["Görsel değerlendirmesi için sahne yok."]
    filled_sources = [str(s.get("visual_source") or "").strip() for s in slots if str(s.get("media_path") or "").strip()]
    filled = len(filled_sources)
    if filled == 0:
        return 0, ["Görsel medya eksik (0 sahne dolu)."]
    ratio = filled / len(slots)
    score = round(ratio * 100)
    issues: list[str] = [f"Görsel doluluk oranı düşük ({filled}/{len(slots)} sahne)."] if ratio < 0.75 else []
    if filled >= 3 and all(src == "data_card" for src in filled_sources):
        score = min(score, 74)
        issues.append("Yalnızca tipografik kartlar kullanıldı; kanal havuzu/Pexels/AI görsel eklenebilir.")
    else:
        streak_src = _find_source_streak(slots)
        if streak_src:
            score -= 15
            issues.append(f"Arka arkaya 2'den fazla aynı görsel kaynak ({streak_src}).")
    return max(0, min(100, score)), issues


def _score_recipe_fidelity(slots: list[dict[str, object]], recipe: dict[str, object] | None) -> tuple[int, list[str]]:
    if not isinstance(recipe, dict) or not slots:
        return 85, []
    raw_rhythm = recipe.get("rhythm")
    rhythm: dict[str, object] = {str(k): v for k, v in raw_rhythm.items()} if isinstance(raw_rhythm, dict) else {}
    raw_beats = recipe.get("beats")
    beats: list[object] = list(raw_beats) if isinstance(raw_beats, list) else []
    target_cnt = len(beats) if beats else int(str(rhythm.get("scene_count") or len(slots)))
    score = 100
    issues: list[str] = []
    if abs(len(slots) - target_cnt) > 1:
        score -= 20
        issues.append(f"Sahne sayısı reçeteden farklı ({len(slots)} vs {target_cnt}).")
    raw_avg = rhythm.get("avg_cut_sec")
    if raw_avg:
        try:
            avg_cut = sum(_slot_span(s) for s in slots) / len(slots)
            if abs(avg_cut - float(str(raw_avg))) > 1.8:
                score -= 15
                issues.append("Ortalama kesim süresi reçeteden sapıyor.")
        except (TypeError, ValueError):
            pass
    return max(0, min(100, score)), issues


def _score_accuracy(narration: str, research_facts: list[str] | None) -> tuple[int, list[str]]:
    facts = [f.strip() for f in (research_facts or []) if f.strip()]
    if not facts:
        return 85, []
    narr_nums = set(re.findall(r"\d+(?:[.,]\d+)?", narration or ""))
    fact_nums = set(re.findall(r"\d+(?:[.,]\d+)?", " ".join(facts)))
    issues: list[str] = []
    score = 96
    if narr_nums and fact_nums and not (narr_nums & fact_nums):
        score -= 25
        issues.append("Senaryodaki sayılar araştırma bulgularıyla eşleşmiyor.")
    narr_toks = {w for w in _words(narration) if len(w) >= 4}
    fact_toks = {w for w in _words(" ".join(facts)) if len(w) >= 4}
    if not (narr_toks & fact_toks):
        score -= 25
        issues.append("Senaryo doğrulanan araştırma bulgularına yeterince dayanmıyor.")
    return max(0, min(100, score)), issues


def _score_loop(slots: list[dict[str, object]]) -> tuple[int, list[str]]:
    if not slots:
        return 45, ["Kapanış sahnesi eksik."]
    last = slots[-1]
    last_sub = str(last.get("subtitle") or "").strip()
    if not last_sub:
        return 45, ["Son sahne altyazısı boş."]
    first_toks = {w for w in _words(str(slots[0].get("subtitle") or "")) if len(w) >= 4}
    last_toks = {w for w in _words(last_sub) if len(w) >= 4}
    has_seam = str(last.get("transition") or "") == "loop_seam"
    has_cue = bool(set(_words(last_sub)) & _LOOP_CUES) or bool(first_toks & last_toks)
    if has_seam or has_cue:
        return 94, []
    return 78, ["Kapanış sahnesinde başlangıca döngü bağlantısı zayıf."]


def evaluate_short_draft(
    slots: list[dict[str, object]],
    narration: str,
    recipe: dict[str, object] | None = None,
    research_facts: list[str] | None = None,
    visual_summary: dict[str, int] | None = None,
    *,
    revision_count: int = 0,
    has_audio: bool | None = None,
) -> dict[str, object]:
    """Taslak Shorts kurgusunu 6 eksende (0–100) puanlar ve iyileştirme bulgularını döndürür."""
    h_sc, h_is = _score_hook(slots, narration)
    p_sc, p_is = _score_pacing(slots, narration, recipe)
    v_sc, v_is = _score_visual_relevance(slots, visual_summary)
    r_sc, r_is = _score_recipe_fidelity(slots, recipe)
    a_sc, a_is = _score_accuracy(narration, research_facts)
    l_sc, l_is = _score_loop(slots)
    axes = {
        "hook": h_sc,
        "pacing": p_sc,
        "visual_relevance": v_sc,
        "recipe_fidelity": r_sc,
        "accuracy": a_sc,
        "loop": l_sc,
    }
    overall = round(sum(axes.values()) / 6)
    passed = overall >= 85
    issues = h_is + p_is + v_is + r_is + a_is + l_is
    filled = sum(1 for s in slots if str(s.get("media_path") or "").strip())
    if slots and filled == 0:
        overall, passed = min(overall, 45), False
    elif slots and (filled / len(slots)) < 0.5:
        overall, passed = min(overall, 65), False
    if has_audio is False:
        overall, passed = min(overall, 65), False
        issues.insert(0, "Seslendirme üretilmedi.")
    return {
        "overall": overall,
        "passed": passed,
        "pass_threshold": 85,
        "axes": axes,
        "issues": issues[:6],
        "revision_count": revision_count,
    }
