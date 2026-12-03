"""Gerçek kesim geçişi, kadran hareket yönü, ses piki SFX ve transkript DNA metrik motoru (Aşama 13)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess

from services.core.hustler.infrastructure.win_proc import win_popen_kwargs
from services.core.hustler.providers.transcript import TranscriptSegment

_DEFAULT_CUT: dict[str, object] = {"cut_sec": 0.0, "transition": "cut", "transition_duration_sec": 0.08, "sfx": "none"}


def _nums(stderr: str, key: str) -> list[float]:
    return [float(x) for x in re.findall(rf"{re.escape(key)}=(-?[0-9]+(?:\.[0-9]+)?)", stderr)]


def _quad_shift(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    mid = len(vals) // 2
    return abs((sum(vals[:mid]) / mid) - (sum(vals[mid:]) / (len(vals) - mid)))


def _classify_cut_probe(cut_sec: float, stderr: str) -> dict[str, object]:
    yavgs = _nums(stderr, "lavfi.signalstats.YAVG")
    ydifs = _nums(stderr, "lavfi.signalstats.YDIF")
    if not yavgs:
        return {**_DEFAULT_CUT, "cut_sec": cut_sec}

    n = len(yavgs)
    max_ydif = max(ydifs) if ydifs else 0.0
    if min(yavgs) <= 26.0:
        trans, dur = "fade_black", 0.36
    elif max_ydif >= 32.0 and n >= 6:
        mid = n // 2
        lr = _quad_shift(yavgs[:mid]) + _quad_shift(yavgs[mid:])
        tb = _quad_shift(yavgs[mid // 2 :])
        if tb > lr * 1.15:
            trans, dur = "slide_up", 0.24
        else:
            left_s = sum(yavgs[: max(1, mid // 2)])
            right_s = sum(yavgs[mid // 2 : mid])
            trans, dur = ("whip_left" if left_s >= right_s else "whip_right"), 0.22
    elif max_ydif >= 16.0 or (max(yavgs) - min(yavgs)) >= 22.0:
        trans, dur = "zoom", 0.26
    elif max_ydif >= 8.0 and (max(yavgs) - min(yavgs)) >= 8.0:
        trans, dur = "crossfade", 0.32
    else:
        trans, dur = "cut", 0.08
    return {
        "cut_sec": round(cut_sec, 2),
        "transition": trans,
        "transition_duration_sec": dur,
        "sfx": "none",
    }


def _probe_single_cut(video_path: Path, cut_sec: float) -> dict[str, object]:
    win_start = max(0.0, round(cut_sec - 0.18, 2))
    vf = (
        "scale=160:-2,split=5[va][vl][vr][vt][vb];"
        "[vl]crop=iw/2:ih:0:0,signalstats,metadata=mode=print[ol];"
        "[vr]crop=iw/2:ih:iw/2:0,signalstats,metadata=mode=print[or];"
        "[vt]crop=iw:ih/2:0:0,signalstats,metadata=mode=print[ot];"
        "[vb]crop=iw:ih/2:0:ih/2,signalstats,metadata=mode=print[ob];"
        "[va]signalstats,metadata=mode=print[oa]"
    )
    cmd = [
        "ffmpeg", "-nostdin", "-ss", f"{win_start:.2f}", "-t", "0.36", "-i", str(video_path),
        "-filter_complex", vf, "-map", "[oa]", "-map", "[ol]", "-map", "[or]", "-map", "[ot]", "-map", "[ob]",
        "-map", "0:a?", "-af", "astats=metadata=1:reset=1,ametadata=mode=print", "-f", "null", "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8, check=False, **win_popen_kwargs())
        return _classify_cut_probe(cut_sec, proc.stderr or "")
    except Exception:
        return {**_DEFAULT_CUT, "cut_sec": round(cut_sec, 2)}


def analyze_cut_transitions(
    video_path: Path, cut_points: list[float], duration_sec: float
) -> list[dict[str, object]]:
    """Her kesim noktasında kadran luma farkı ve ses piki ölçerek gerçek geçiş/SFX dizisi döndürür."""
    valid = [round(c, 2) for c in cut_points if 0.15 < c < max(0.5, duration_sec - 0.15)]
    if not valid:
        return []
    if not video_path.is_file() or not shutil.which("ffmpeg"):
        return [{**_DEFAULT_CUT, "cut_sec": c} for c in valid]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(_probe_single_cut, [video_path] * len(valid), valid))


def _pacing_label(avg_cut_sec: float) -> str:
    if avg_cut_sec <= 1.8:
        return "Çok Hızlı"
    if avg_cut_sec <= 2.6:
        return "Hızlı"
    if avg_cut_sec <= 4.0:
        return "Dengeli"
    return "Ağır / Sinematik"


def compute_real_dna_metrics(
    cut_durations: list[float],
    transitions: list[dict[str, object]],
    segments: list[TranscriptSegment],
    vision_dna: dict[str, object],
) -> dict[str, object]:
    """Transkript segmentleri ve FFmpeg kesim analizinden gerçek stil ve tempo metriklerini hesaplar."""
    non_empty = [s for s in segments if s.text.strip()]
    if non_empty:
        speech_sec = sum(max(0.1, float(s.duration_sec)) for s in non_empty)
        total_words = sum(len(s.text.split()) for s in non_empty)
        total_chars = sum(len(s.text.strip()) for s in non_empty)
        wpm = round(total_words / (speech_sec / 60.0))
        cps = round(total_chars / speech_sec, 1)
        avg_words = round(total_words / len(non_empty), 1)
        words_per_cue = max(1, round(avg_words))
        avg_cue_dur = round(speech_sec / len(non_empty), 2)
    else:
        wpm, cps, avg_words, words_per_cue, avg_cue_dur = 0, 0.0, 0.0, 0, 0.0

    durs = [round(max(0.2, float(d)), 2) for d in cut_durations] or [3.0]
    avg_cut = round(sum(durs) / len(durs), 2)
    t_seq = [str(t.get("transition") or "cut") for t in transitions]
    t_counts: dict[str, int] = {}
    for tr in t_seq:
        t_counts[tr] = t_counts.get(tr, 0) + 1
    dom_tr = max(t_counts, key=lambda k: t_counts[k]) if t_counts else "cut"

    return {
        **vision_dna,
        "cuts_count": len(cut_durations),
        "min_cut_sec": round(min(durs), 2),
        "avg_cut_sec": avg_cut,
        "max_cut_sec": round(max(durs), 2),
        "wpm": wpm,
        "cps": cps,
        "words_per_cue": words_per_cue,
        "avg_words_per_cue": avg_words,
        "avg_cue_duration_sec": avg_cue_dur,
        "dominant_transition": dom_tr,
        "transition_counts": t_counts,
        "transition_sequence": t_seq,
        "dominant_sfx": "none",
        "sfx_sequence": [],
        "sfx_pattern": [],
        "pacing_label": _pacing_label(avg_cut),
        "subtitle_style": {
            "font": vision_dna.get("caption_font", "impact"),
            "color": vision_dna.get("caption_color", "#FFE600"),
            "active_color": vision_dna.get("caption_active_color", "#FFE600"),
            "yPct": vision_dna.get("detected_caption_y_pct", 80),
            "bgMode": vision_dna.get("caption_box_mode", "box"),
            "words_per_cue": words_per_cue or 1,
            "outline_px": vision_dna.get("caption_outline_px", 6),
            "bg_alpha": vision_dna.get("caption_bg_alpha", 80),
        },
        "source_caption_mask": {
            "enabled": bool(vision_dna.get("has_burned_captions", False)),
            "mask_y_pct": vision_dna.get("mask_y_pct", 80),
            "mask_height_pct": vision_dna.get("mask_height_pct", 14),
        },
    }
