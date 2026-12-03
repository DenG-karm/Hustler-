from __future__ import annotations

import base64
import json
import re
from typing import Optional

import httpx
import structlog

from services.core.hustler.api.routes.pipeline import _resolve_env_key
from services.core.hustler.services.caption_band_detector import detect_burned_caption_band

logger = structlog.get_logger()

_VALID_FONTS = frozenset({"impact", "sans", "serif", "mono", "pop"})
_VALID_SIZES = frozenset({"sm", "md", "lg", "xl"})
_VALID_LAYOUTS = frozenset({"fullscreen", "split_vertical", "center_overlay"})
_VALID_MOTIONS = frozenset(
    {"none", "zoom_in", "zoom_out", "pulse", "push_in", "pull_out", "slow_zoom", "slide_left", "slide_right", "parallax"}
)
_VALID_TRANSITIONS = frozenset({"cut", "crossfade", "fade_black", "whip", "whip_left", "whip_right", "zoom", "pop", "slide_up"})
_VALID_SFX = frozenset({"none", "whoosh", "pop", "impact", "glitch", "riser"})
_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _clamp_int(val: object, lo: int, hi: int, default: int) -> int:
    try:
        if isinstance(val, (int, float, str)) and not isinstance(val, bool):
            return max(lo, min(hi, int(round(float(val)))))
    except (TypeError, ValueError):
        pass
    return default


def _clean_hex(val: object, default: str) -> str:
    raw = str(val or "").strip()
    return raw.upper() if _HEX_RE.fullmatch(raw) else default


def _clean_one_scene_spec(item: object) -> dict[str, str]:
    if not isinstance(item, dict):
        return {}
    spec: dict[str, str] = {}
    for key, allowed in (
        ("layout", _VALID_LAYOUTS), ("motion", _VALID_MOTIONS), ("transition", _VALID_TRANSITIONS), ("sfx", _VALID_SFX),
    ):
        val = str(item.get(key) or "").strip()
        if val in allowed:
            spec[key] = val
    prompt = str(item.get("prompt") or "").strip()
    if prompt:
        spec["prompt"] = prompt[:300]
    return spec


def _clean_scene_specs(raw_specs: object, slot_count: int) -> list[dict[str, str]]:
    if not isinstance(raw_specs, list):
        return []
    return [s for s in (_clean_one_scene_spec(it) for it in raw_specs[: max(1, slot_count)]) if s]


def _default_vision_dna(
    has_video: bool,
    has_audio: bool,
    width: int,
    height: int,
    fps: float,
    words_per_cue: int,
    frames: Optional[list[bytes]] = None,
) -> dict[str, object]:
    band = detect_burned_caption_band(frames) if frames else {}
    y_pct = _clamp_int(band.get("detected_caption_y_pct"), 15, 88, 80 if has_audio else 78)
    burned = bool(band.get("has_burned_captions", False)) if frames else has_video
    box_mode = str(band.get("caption_box_mode") or "outline")
    cap_color = str(band.get("caption_color") or "#FFE600")
    raw_font = str(band.get("caption_font") or "")
    raw_size = str(band.get("caption_size") or "")
    cap_font = raw_font if raw_font in _VALID_FONTS else ("impact" if words_per_cue <= 2 else "sans")
    cap_size = raw_size if raw_size in _VALID_SIZES else ("xl" if words_per_cue <= 1 else "lg")
    cap_outline = _clamp_int(band.get("caption_outline_px"), 0, 20, 6)
    return {
        "detected_caption_y_pct": y_pct,
        "caption_box_mode": box_mode if box_mode in {"box", "outline"} else "outline",
        "has_burned_captions": burned,
        "mask_x_pct": _clamp_int(band.get("mask_x_pct"), 0, 45, 10),
        "mask_w_pct": _clamp_int(band.get("mask_w_pct"), 20, 100, 80),
        "mask_y_pct": _clamp_int(band.get("mask_y_pct"), 10, 95, y_pct),
        "mask_height_pct": _clamp_int(band.get("mask_height_pct"), 5, 35, 14),
        "caption_font": cap_font,
        "caption_size": cap_size,
        "caption_color": cap_color,
        "caption_active_color": cap_color,
        "caption_uppercase": bool(burned),
        "caption_outline_px": cap_outline,
        "caption_bg_alpha": 85 if box_mode == "box" else 75,
        "width": width, "height": height, "fps": fps,
        "ocr_captions": [], "scene_specs": [],
    }


def _parse_vision_dna(text: str, default_y: int, default_mode: str, default_burned: bool) -> tuple[int, str, bool]:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return default_y, default_mode, default_burned
    try:
        parsed = json.loads(m.group(0))
        if not isinstance(parsed, dict):
            return default_y, default_mode, default_burned
        y_pct = _clamp_int(parsed.get("detected_caption_y_pct", default_y), 15, 88, default_y)
        raw_mode = str(parsed.get("caption_box_mode") or default_mode)
        box_mode = raw_mode if raw_mode in {"box", "outline"} else default_mode
        return y_pct, box_mode, bool(parsed.get("has_burned_captions", default_burned))
    except Exception:
        return default_y, default_mode, default_burned


def _merge_vision_payload(text: str, base: dict[str, object], slot_count: int) -> dict[str, object]:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return base
    try:
        parsed = json.loads(m.group(0))
    except Exception:
        return base
    if not isinstance(parsed, dict):
        return base
    out = dict(base)
    y_def = _clamp_int(base.get("detected_caption_y_pct"), 15, 88, 78)
    y_pct = _clamp_int(parsed.get("detected_caption_y_pct"), 15, 88, y_def)
    raw_mode = str(parsed.get("caption_box_mode") or base["caption_box_mode"])
    raw_font = str(parsed.get("caption_font") or base["caption_font"])
    raw_size = str(parsed.get("caption_size") or base.get("caption_size", "lg"))
    has_burned = bool(parsed.get("has_burned_captions", base["has_burned_captions"]))
    raw_mask_y = _clamp_int(parsed.get("mask_y_pct"), 10, 95, y_pct)
    aligned_mask_y = y_pct if (has_burned and abs(raw_mask_y - y_pct) > 25) else raw_mask_y
    final_y = aligned_mask_y if (has_burned and abs(y_pct - aligned_mask_y) > 6) else y_pct
    raw_mask_h = _clamp_int(parsed.get("mask_height_pct"), 5, 35, 14)
    raw_ocr = parsed.get("ocr_captions")
    out["detected_caption_y_pct"] = final_y
    out["caption_box_mode"] = raw_mode if raw_mode in {"box", "outline"} else base["caption_box_mode"]
    out["has_burned_captions"] = has_burned
    out["mask_x_pct"] = _clamp_int(parsed.get("mask_x_pct"), 0, 45, _clamp_int(base.get("mask_x_pct"), 0, 45, 10))
    out["mask_w_pct"] = _clamp_int(parsed.get("mask_w_pct"), 20, 100, _clamp_int(base.get("mask_w_pct"), 20, 100, 80))
    out["mask_y_pct"] = aligned_mask_y
    out["mask_height_pct"] = max(12, raw_mask_h) if has_burned else raw_mask_h
    out["caption_font"] = raw_font if raw_font in _VALID_FONTS else base["caption_font"]
    out["caption_size"] = raw_size if raw_size in _VALID_SIZES else base.get("caption_size", "lg")
    out["caption_color"] = _clean_hex(parsed.get("caption_color"), str(base["caption_color"]))
    out["caption_active_color"] = _clean_hex(parsed.get("caption_active_color"), str(out["caption_color"]))
    out["caption_uppercase"] = bool(parsed.get("caption_uppercase", base["caption_uppercase"]))
    out["caption_outline_px"] = _clamp_int(parsed.get("caption_outline_px"), 0, 20, _clamp_int(base.get("caption_outline_px"), 0, 20, 6))
    out["caption_bg_alpha"] = _clamp_int(parsed.get("caption_bg_alpha"), 0, 100, 80)
    out["ocr_captions"] = [str(c).strip()[:160] for c in raw_ocr if str(c).strip()] if isinstance(raw_ocr, list) else []
    out["scene_specs"] = _clean_scene_specs(parsed.get("scene_specs"), slot_count)
    return out


async def analyze_frames_vision_v2(
    frames: list[bytes],
    has_video: bool,
    has_audio: bool,
    width: int = 1080,
    height: int = 1920,
    fps: float = 30.0,
    slot_count: int = 3,
    words_per_cue: int = 2,
) -> dict[str, object]:
    base = _default_vision_dna(has_video, has_audio, width, height, fps, words_per_cue, frames=frames)
    api_key = _resolve_env_key("GEMINI_API_KEY")
    if not api_key or not frames:
        return base
    prompt_txt = (
        f"Inspect these {min(6, len(frames))} 9:16 Shorts frames and respond ONLY with valid JSON: "
        '{"detected_caption_y_pct": int(15-88), "caption_box_mode": "box"|"outline", '
        '"has_burned_captions": bool, "mask_x_pct": int(0-45), "mask_w_pct": int(20-100), '
        '"mask_y_pct": int(10-95), "mask_height_pct": int(5-35), '
        '"caption_font": "impact"|"sans"|"serif"|"mono"|"pop", "caption_size": "sm"|"md"|"lg"|"xl", '
        '"caption_color": "#RRGGBB", "caption_active_color": "#RRGGBB", "caption_uppercase": bool, '
        '"caption_outline_px": int(0-20), "caption_bg_alpha": int(0-100), "ocr_captions": ["text seen on screen"], '
        f'"scene_specs": [{{"layout": "fullscreen"|"split_vertical"|"center_overlay", '
        f'"transition": "cut"|"crossfade"|"fade_black"|"whip"|"zoom"|"pop"|"slide_up", '
        f'"sfx": "none"|"whoosh"|"pop"|"impact"|"glitch"|"riser", '
        f'"motion": "zoom_in"|"zoom_out"|"pulse"|"push_in"|"none", "prompt": "visual prompt"}}]}} (up to {slot_count} scenes).'
    )
    parts: list[dict[str, object]] = [{"text": prompt_txt}]
    for raw in frames[:6]:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(raw).decode("ascii")}})
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    body: dict[str, object] = {
        "contents": [{"parts": parts}],
        "generationConfig": {"thinkingConfig": {"thinkingBudget": 0}, "responseMimeType": "application/json"},
    }
    try:
        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(url, json=body)
        if resp.status_code != 200:
            return base
        data = resp.json()
        cands = data.get("candidates") if isinstance(data, dict) else None
        if isinstance(cands, list) and cands:
            txt = str(((cands[0].get("content") or {}).get("parts") or [{}])[0].get("text") or "")
            return _merge_vision_payload(txt, base, slot_count)
    except Exception as exc:
        logger.warning("gemini_vision_dna_v2_fallback", error=str(exc))
    return base
