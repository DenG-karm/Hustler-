from __future__ import annotations

import base64
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Optional

import httpx
import structlog

from services.core.hustler.api.routes.pipeline import _resolve_env_key

logger = structlog.get_logger()


def _resolve_video_file(base_video_path: str) -> Optional[Path]:
    raw = base_video_path.strip()
    if not raw:
        return None
    name = Path(raw).name
    media_root = Path("assets/channel_media")
    extra = list(media_root.glob(f"*/{name}")) if media_root.is_dir() else []
    for candidate in (Path(raw), Path("assets/video") / name, *extra):
        if candidate.is_file() and candidate.stat().st_size > 256:
            return candidate
    return None


def _probe_media_meta(video_file: Path, fallback_duration: float) -> tuple[float, bool]:
    dur = max(6.0, fallback_duration)
    if not shutil.which("ffprobe"):
        return round(dur, 1), True
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(video_file)],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
        data = json.loads(proc.stdout or "{}")
        fmt_dur = float(str(data.get("format", {}).get("duration", 0.0) or 0.0))
        if fmt_dur > 1.0:
            dur = round(fmt_dur, 1)
        streams = data.get("streams")
        has_audio = any(isinstance(s, dict) and s.get("codec_type") == "audio" for s in streams) if isinstance(streams, list) else True
        return dur, has_audio
    except Exception:
        return round(dur, 1), True


def _detect_scene_cuts(video_file: Path, duration: float) -> list[float]:
    if not shutil.which("ffmpeg"):
        return []
    try:
        proc = subprocess.run(
            ["ffmpeg", "-nostdin", "-i", str(video_file), "-vf", "select='gt(scene,0.22)',showinfo", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        raw_times = [round(float(m), 1) for m in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr or "")]
        cuts: list[float] = []
        for t in sorted(set(raw_times)):
            if 0.6 <= t <= duration - 0.6 and (not cuts or t - cuts[-1] >= 0.7):
                cuts.append(t)
        return cuts[:15]
    except Exception:
        return []


def _slot_sfx_for_cut(idx: int, transition: str) -> str:
    if idx == 0:
        return "none"
    if transition in {"whip", "whip_left", "whip_right", "zoom"}:
        return "whoosh"
    if transition in {"cut", "pop"}:
        return "pop"
    return "whoosh" if idx % 2 == 1 else "none"


def _build_slot_item(idx: int, total: int, start_t: float, end_t: float) -> dict[str, object]:
    seg = round(max(0.5, end_t - start_t), 1)
    transition = "zoom" if idx == 0 else ("whip" if seg < 1.8 else ("crossfade" if idx % 2 == 1 else "cut"))
    motion = ("zoom_in", "zoom_out", "pulse", "zoom_in")[idx % 4]
    role = "Kanca / Giriş" if idx == 0 else ("Kapanış & Vurgu" if idx == total - 1 else f"Gelişme Sahnesi {idx}")
    return {
        "slot_id": f"slot_{idx + 1}",
        "label": f"#{idx + 1} {role}",
        "media_type": "video" if idx % 2 == 1 else "image",
        "media_path": "",
        "start_sec": round(start_t, 1),
        "end_sec": round(end_t, 1),
        "layout": "fullscreen",
        "transition": transition,
        "motionEffect": motion,
        "keepTemplateAudio": True,
        "fitMode": "cover",
        "sfx": _slot_sfx_for_cut(idx, transition),
        "sfxVolume": 0.8,
        "mediaOffsetSec": 0.0,
        "directive": f"9:16 dikey kurgu ({seg}s), {transition} geçişi ve {motion} kamera hareketi.",
        "prompt": "Cinematic vertical 9:16 shot, dramatic volumetric lighting, 8k photorealistic --ar 9:16 --v 6.0",
        "subtitle": "",
    }


def _extract_sample_frames(video_file: Optional[Path], dur: float) -> list[bytes]:
    if video_file is None or not shutil.which("ffmpeg"):
        return []
    frames: list[bytes] = []
    with tempfile.TemporaryDirectory(prefix="hustler_dna_") as tmp:
        for i, ratio in enumerate((0.2, 0.5, 0.8)):
            out_img = Path(tmp) / f"f_{i}.jpg"
            cmd = [
                "ffmpeg", "-y", "-nostdin", "-ss", f"{max(0.1, dur * ratio):.2f}",
                "-i", str(video_file), "-frames:v", "1", "-q:v", "5", str(out_img),
            ]
            subprocess.run(cmd, capture_output=True, timeout=6, check=False)
            if out_img.is_file() and out_img.stat().st_size > 100:
                frames.append(out_img.read_bytes())
    return frames


def _parse_vision_dna(text: str, default_y: int, default_mode: str, default_burned: bool) -> tuple[int, str, bool]:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return default_y, default_mode, default_burned
    try:
        parsed = json.loads(m.group(0))
        if not isinstance(parsed, dict):
            return default_y, default_mode, default_burned
        raw_y = parsed.get("detected_caption_y_pct", default_y)
        y_pct = max(15, min(88, int(str(raw_y)))) if isinstance(raw_y, (int, float, str)) else default_y
        raw_mode = str(parsed.get("caption_box_mode") or default_mode)
        box_mode = raw_mode if raw_mode in {"box", "outline"} else default_mode
        burned = bool(parsed.get("has_burned_captions", default_burned))
        return y_pct, box_mode, burned
    except Exception:
        return default_y, default_mode, default_burned


async def _analyze_frames_vision(frames: list[bytes], has_video: bool, has_audio: bool) -> tuple[int, str, bool]:
    default_y = 80 if has_audio else 78
    default_mode, default_burned = "box", has_video
    api_key = _resolve_env_key("GEMINI_API_KEY")
    if not api_key or not frames:
        return default_y, default_mode, default_burned
    parts: list[dict[str, object]] = [
        {
            "text": (
                "Inspect these 9:16 Shorts frames and respond ONLY with JSON: "
                '{"detected_caption_y_pct": int(15-88), "caption_box_mode": "box"|"outline", "has_burned_captions": bool}.'
            )
        }
    ]
    for raw in frames[:3]:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(raw).decode("ascii")}})
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json={"contents": [{"parts": parts}]})
        if resp.status_code != 200:
            return default_y, default_mode, default_burned
        data = resp.json()
        cands = data.get("candidates") if isinstance(data, dict) else None
        if isinstance(cands, list) and cands:
            txt = str(((cands[0].get("content") or {}).get("parts") or [{}])[0].get("text") or "")
            return _parse_vision_dna(txt, default_y, default_mode, default_burned)
    except Exception as exc:
        logger.warning("gemini_vision_dna_fallback", error=str(exc))
    return default_y, default_mode, default_burned


async def deconstruct_template_video_v2(
    base_video_path: str, fallback_duration: float = 15.0, narration: str = ""
) -> tuple[float, list[dict[str, object]], bool, dict[str, object], dict[str, object]]:
    dur, slots, has_audio = deconstruct_template_video(base_video_path, fallback_duration)
    vfile = _resolve_video_file(base_video_path)
    avg_cut = round(dur / max(1, len(slots)), 2)
    words_per_cue = 1 if avg_cut < 2.0 else (2 if avg_cut <= 3.5 else 3)
    wpm = round((len(narration.split()) / max(0.1, dur / 60.0))) if narration.strip() else (155 if avg_cut < 2.2 else 135)
    frames = _extract_sample_frames(vfile, dur)
    y_pct, box_mode, burned = await _analyze_frames_vision(frames, vfile is not None, has_audio)
    dna: dict[str, object] = {
        "avg_cut_sec": avg_cut, "cuts_count": len(slots), "wpm": wpm, "words_per_cue": words_per_cue,
        "has_audio": has_audio, "detected_caption_y_pct": y_pct,
        "caption_box_mode": box_mode, "has_burned_captions": burned,
    }
    sub_style: dict[str, object] = {
        "font": "impact" if words_per_cue <= 2 else "sans",
        "size": "xl" if words_per_cue == 1 else "lg",
        "color": "#FFE600", "yPct": y_pct, "bgMode": box_mode,
        "words_per_cue": words_per_cue, "active_color": "#FFE600",
        "uppercase": True, "outline_px": 6,
        "bg_alpha": 85 if burned else 75, "mask_source_caption": burned,
    }
    return dur, slots, has_audio, dna, sub_style


def deconstruct_template_video(
    base_video_path: str, fallback_duration: float = 15.0
) -> tuple[float, list[dict[str, object]], bool]:
    dur = max(6.0, fallback_duration)
    has_audio = True
    cuts: list[float] = []
    vfile = _resolve_video_file(base_video_path)
    if vfile is not None:
        dur, has_audio = _probe_media_meta(vfile, dur)
        cuts = _detect_scene_cuts(vfile, dur)
    if not cuts:
        cuts = [round(min(3.0, dur * 0.25), 1), round(min(dur - 2.0, dur * 0.75), 1)]
    points = [0.0, *cuts, round(dur, 1)]
    total = len(points) - 1
    return round(dur, 1), [_build_slot_item(i, total, points[i], points[i + 1]) for i in range(total)], has_audio


def default_template_slots(duration_sec: float) -> list[dict[str, object]]:
    return deconstruct_template_video("", duration_sec)[1]


def build_template_cues(narration: str, duration_sec: float) -> list[dict[str, object]]:
    sentences = [s.strip() for s in narration.replace("\n", " ").split(".") if s.strip()] or [narration.strip() or "Kanca ve ana kurgu metni."]
    step = round(max(2.0, duration_sec / len(sentences)), 1)
    cues: list[dict[str, object]] = []
    cursor = 0.0
    for idx, sent in enumerate(sentences):
        end_t = round(min(duration_sec, cursor + step), 1) if idx < len(sentences) - 1 else round(duration_sec, 1)
        cues.append({"index": idx + 1, "start_sec": round(cursor, 1), "end_sec": max(round(cursor + 0.5, 1), end_t), "text": f"{sent}."})
        cursor = end_t
    return cues
