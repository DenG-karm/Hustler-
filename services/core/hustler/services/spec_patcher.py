"""Sohbet komutundan hedefli spec yaması (K4 Cerrahi Düzenleme)."""

from __future__ import annotations

import json
import re
from typing import Literal

from fastapi import Request

from services.core.hustler.api.routes.channel_media import build_template_cues
from services.core.hustler.api.routes.pipeline import _resolve_chat_llm, _resolve_env_key
from services.core.hustler.services.assistant_router import ModelMode, execute_routed_chat
from services.core.hustler.services.short_critic import evaluate_short_draft
from services.core.hustler.storage.channels import ChannelTemplate

_SIZES = ("sm", "md", "lg", "xl")
_COLOR_MAP = {"sarı": "#FFE600", "beyaz": "#FFFFFF", "mavi": "#00F0FF", "yeşil": "#00FF66"}
_FONT_MAP = ("impact", "sans", "serif", "mono", "pop")
_VALID_MOTIONS = frozenset({
    "none", "zoom_in", "zoom_out", "pulse", "push_in", "pull_out",
    "slow_zoom", "slide_left", "slide_right", "hud_scan", "hud_glow", "parallax",
})
_VALID_TRANS = frozenset({
    "cut", "crossfade", "fade_black", "whip", "whip_left", "whip_right", "zoom", "pop", "slide_up", "loop_seam",
})
_STYLE_CUES = ("altyazı", "font", "büyüt", "küçült", "sarı", "beyaz", "mavi", "yeşil", "kutu", "kontur", "yukarı", "aşağı", "orta")
_PACING_CUES = ("tempolu", "hızlandır", "kısalt", "uzat")


def _parse_edit_targets(instruction: str, slot_count: int) -> tuple[list[int], bool, bool]:
    low = instruction.lower()
    indices: list[int] = []
    for m in re.finditer(r"(?:(\d+)\s*\.\s*sahne|sahne\s*(\d+)|#(\d+))", low):
        num = int(next(g for g in m.groups() if g is not None))
        if 1 <= num <= slot_count and (num - 1) not in indices:
            indices.append(num - 1)
    if slot_count > 0 and any(k in low for k in ("ilk sahne", "kanca", "hook", "/kanca")) and 0 not in indices:
        indices.append(0)
    if slot_count > 0 and any(k in low for k in ("son sahne", "kapanış", "döngü")) and (slot_count - 1) not in indices:
        indices.append(slot_count - 1)
    is_style = any(k in low for k in _STYLE_CUES)
    is_pacing = any(k in low for k in _PACING_CUES)
    if slot_count > 0 and any(k in low for k in ("sahneleri", "altyazıları", "tümünü", "videonun içerisine", "kurguya uygun")) and not indices:
        indices = list(range(slot_count))
    if not indices and not is_style and slot_count > 0:
        indices = [0]
    return indices, is_style, is_pacing


def _step_size(cur: str, direction: int) -> str:
    idx = _SIZES.index(cur) if cur in _SIZES else 2
    return _SIZES[max(0, min(len(_SIZES) - 1, idx + direction))]


def _patch_sub_pos_and_font(style: dict[str, object], low: str, changes: list[str]) -> None:
    for pos_word, y_val in (("yukarı", 30), ("orta", 50), ("aşağı", 80)):
        if pos_word in low:
            style["yPct"] = y_val
            changes.append(f"Altyazı konumu {pos_word} (%{y_val}) ayarlandı")
            break
    for f_name in _FONT_MAP:
        if f_name in low:
            style["font"] = f_name
            changes.append(f"Altyazı fontu {f_name} yapıldı")
            break


def _patch_subtitle_style(
    cur_style: dict[str, object] | None, instruction: str
) -> tuple[dict[str, object], list[str]]:
    style: dict[str, object] = dict(cur_style or {"font": "impact", "size": "lg", "color": "#FFE600", "yPct": 80, "bgMode": "box"})
    low = instruction.lower()
    changes: list[str] = []

    if any(k in low for k in ("büyüt", "büyük")):
        nxt = _step_size(str(style.get("size") or "md"), 1)
        style["size"] = nxt
        changes.append(f"Altyazı boyutu büyütüldü ({nxt})")
    elif any(k in low for k in ("küçült", "küçük")):
        nxt = _step_size(str(style.get("size") or "lg"), -1)
        style["size"] = nxt
        changes.append(f"Altyazı boyutu küçültüldü ({nxt})")

    for word, hex_col in _COLOR_MAP.items():
        if word in low:
            style["color"] = hex_col
            changes.append(f"Altyazı rengi {word} ({hex_col}) yapıldı")
            break

    if "kutu" in low:
        style["bgMode"] = "box"
        changes.append("Altyazı kutu moduna alındı")
    elif "kontur" in low:
        style["bgMode"] = "outline"
        changes.append("Altyazı kontur moduna alındı")

    _patch_sub_pos_and_font(style, low, changes)
    return style, changes


def _fallback_slot_patch(slot: dict[str, object], instruction: str) -> dict[str, object]:
    low = instruction.lower()
    cur_sub = str(slot.get("subtitle") or "").strip()
    cur_prompt = str(slot.get("prompt") or "").strip()
    if any(k in low for k in ("komik", "espri", "mizah", "eğlence")):
        sub = f"Şaka bir yana, {cur_sub[:54]} — kimse bunu beklemiyordu!" if cur_sub else "Şaka bir yana, asıl sürpriz tam burada!"
        return {"subtitle": sub, "prompt": f"{cur_prompt}, playful expressive reaction --ar 9:16", "motionEffect": "pulse", "transition": "pop"}
    if any(k in low for k in ("kanca", "güçlendir", "merak")):
        base = re.sub(r"[.!?]+$", "", cur_sub)[:48] or "Asıl gerçek"
        return {"subtitle": f"{base}: neden kimse fark etmedi?", "prompt": f"{cur_prompt}, dramatic high contrast hook --ar 9:16", "motionEffect": "zoom_in", "transition": "zoom"}
    if any(k in low for k in ("tempolu", "hızlandır", "kısalt")):
        words = cur_sub.split()[:7]
        return {"subtitle": " ".join(words) or cur_sub, "motionEffect": "push_in", "transition": "whip"}
    return {"subtitle": f"{cur_sub} ({instruction[:32]})".strip() if cur_sub else instruction[:64]}


def _parse_patch_json(raw: str) -> dict[int, dict[str, object]]:
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE | re.DOTALL).strip()
    m = re.search(r"\{.*\}", fenced, flags=re.DOTALL)
    if not m:
        return {}
    try:
        parsed = json.loads(m.group(0))
    except Exception:
        return {}
    items = parsed.get("patches") if isinstance(parsed, dict) else None
    if not isinstance(items, list):
        return {}
    out: dict[int, dict[str, object]] = {}
    for it in items:
        if isinstance(it, dict) and isinstance(it.get("index"), int):
            out[int(it["index"])] = {str(k): v for k, v in it.items()}
    return out


async def _patch_slots(
    slots: list[dict[str, object]], target_indices: list[int], instruction: str,
    mode: Literal["balanced", "fast", "deep"], niche_label: str, request: Request,
) -> tuple[list[dict[str, object]], list[str]]:
    next_slots = [dict(s) for s in slots]
    if not target_indices:
        return next_slots, []
    targets_desc = [{"index": i, "label": next_slots[i].get("label"), "subtitle": next_slots[i].get("subtitle"), "prompt": next_slots[i].get("prompt")} for i in target_indices]
    llm_prompt = (
        f"Niş: {niche_label}. Kullanıcı komutu: {instruction}. Yalnızca şu sahne indekslerini yamala: {json.dumps(targets_desc, ensure_ascii=False)}. "
        'Başka sahne ekleme/değiştirme. JSON döndür: {"patches": [{"index": 0, "subtitle": "...", "prompt": "... --ar 9:16", "motionEffect": "zoom_in", "transition": "cut"}]}'
    )
    route_mode: ModelMode = "fast" if mode == "fast" else ("deep" if mode == "deep" else "auto")
    raw_reply, _, _ = await execute_routed_chat(
        llm_prompt, route_mode, "concise", instruction,
        _resolve_env_key("GEMINI_API_KEY"), _resolve_env_key("GROQ_API_KEY"),
        lambda: "", llm=_resolve_chat_llm(request),
    )
    llm_patches = _parse_patch_json(raw_reply) if raw_reply else {}
    changes: list[str] = []
    for idx in target_indices:
        patch = llm_patches.get(idx) or _fallback_slot_patch(next_slots[idx], instruction)
        cur = next_slots[idx]
        if str(patch.get("subtitle") or "").strip():
            cur["subtitle"] = str(patch["subtitle"]).strip()
        if str(patch.get("prompt") or "").strip():
            vp = str(patch["prompt"]).strip()
            cur["prompt"] = vp if "--ar 9:16" in vp else f"{vp} --ar 9:16"
        mot = str(patch.get("motionEffect") or "")
        if mot in _VALID_MOTIONS:
            cur["motionEffect"] = mot
        tr = str(patch.get("transition") or "")
        if tr in _VALID_TRANS:
            cur["transition"] = tr
        changes.append(f"Sahne #{idx + 1} güncellendi: {str(cur.get('subtitle') or cur.get('label') or '')[:56]}")
    return next_slots, changes


def _dna_eval_context(dna: dict[str, object]) -> tuple[dict[str, object] | None, list[str], dict[str, int] | None, int]:
    raw_rec, raw_res, raw_vis, raw_critic = dna.get("recipe"), dna.get("research"), dna.get("visual_summary"), dna.get("critic")
    recipe = {str(k): v for k, v in raw_rec.items()} if isinstance(raw_rec, dict) else None
    raw_facts = raw_res.get("facts") if isinstance(raw_res, dict) else None
    facts = [str(f) for f in raw_facts] if isinstance(raw_facts, list) else []
    vis_sum = {str(k): int(str(v)) for k, v in raw_vis.items()} if isinstance(raw_vis, dict) else None
    prev_rev = int(str(raw_critic.get("revision_count") or 0)) if isinstance(raw_critic, dict) else 0
    return recipe, facts, vis_sum, prev_rev


async def apply_chat_edit_patch(
    tpl: ChannelTemplate, instruction: str, mode: Literal["balanced", "fast", "deep"], niche_label: str, request: Request,
) -> tuple[dict[str, object], list[str], list[int]]:
    """Sohbet komutunu yalnızca hedef sahne veya altyazı stiline uygular, diğer sahnelere dokunmaz."""
    target_indices, is_style, _is_pacing = _parse_edit_targets(instruction, len(tpl.slots))
    next_style = tpl.subtitle_style
    style_changes: list[str] = []
    if is_style:
        next_style, style_changes = _patch_subtitle_style(tpl.subtitle_style, instruction)
        if not style_changes and not target_indices and len(tpl.slots) > 0:
            target_indices = list(range(len(tpl.slots)))

    next_slots, slot_changes = await _patch_slots(tpl.slots, target_indices, instruction, mode, niche_label, request)
    changes = [*slot_changes, *style_changes]

    narration = " ".join(str(s.get("subtitle") or "").strip() for s in next_slots if str(s.get("subtitle") or "").strip()) or tpl.narration_script
    cues = build_template_cues(narration, tpl.duration_sec) if target_indices and narration else tpl.subtitle_cues

    dna = dict(tpl.template_dna or {})
    recipe, facts, vis_sum, prev_rev = _dna_eval_context(dna)
    critic = evaluate_short_draft(next_slots, narration, recipe, facts, vis_sum, revision_count=prev_rev)
    dna["critic"] = critic
    if not changes:
        changes.append("Mevcut kurgu korundu")

    patch_dict: dict[str, object] = {
        "slots": next_slots,
        "narration_script": narration,
        "subtitle_cues": cues,
        "subtitle_style": next_style,
        "template_dna": dna,
        "critic": critic,
    }
    return patch_dict, changes, target_indices
