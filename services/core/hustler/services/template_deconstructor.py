from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Optional

import structlog

from services.core.hustler.infrastructure.win_proc import win_popen_kwargs
from services.core.hustler.providers.transcript import TranscriptSegment
from services.core.hustler.services.template_dna_metrics import analyze_cut_transitions, compute_real_dna_metrics
from services.core.hustler.services.template_vision_dna import _parse_vision_dna as _parse_vision_dna, analyze_frames_vision_v2
from services.core.hustler.services.voice_mastering import _word_weight

logger = structlog.get_logger()

_SENSITIVITY_THRESHOLDS: dict[str, float] = {"high": 0.15, "normal": 0.22, "low": 0.35}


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


def _parse_fps_str(raw_rate: object) -> float:
    text = str(raw_rate or "").strip()
    if "/" in text:
        a, b = text.split("/", 1)
        try:
            den = float(b)
            if den > 0:
                return round(float(a) / den, 2)
        except ValueError:
            return 30.0
    try:
        val = float(text)
        return round(val, 2) if val > 0 else 30.0
    except ValueError:
        return 30.0


def _probe_media_meta(video_file: Path, fallback_duration: float) -> tuple[float, bool, int, int, float]:
    dur = max(6.0, fallback_duration)
    if not shutil.which("ffprobe"):
        return round(dur, 1), True, 1080, 1920, 30.0
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(video_file)],
            capture_output=True, text=True, timeout=6, check=False, **win_popen_kwargs(),
        )
        data = json.loads(proc.stdout or "{}")
        fmt_dur = float(str(data.get("format", {}).get("duration", 0.0) or 0.0))
        if fmt_dur > 1.0:
            dur = round(fmt_dur, 1)
        streams = data.get("streams")
        s_list = [s for s in streams if isinstance(s, dict)] if isinstance(streams, list) else []
        has_audio = any(s.get("codec_type") == "audio" for s in s_list) if s_list else True
        v_stream = next((s for s in s_list if s.get("codec_type") == "video"), {})
        w = int(str(v_stream.get("width") or 1080))
        h = int(str(v_stream.get("height") or 1920))
        fps = _parse_fps_str(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "30/1")
        return dur, has_audio, w or 1080, h or 1920, fps
    except Exception:
        return round(dur, 1), True, 1080, 1920, 30.0


def _supplement_even_cuts(cuts: list[float], duration: float) -> list[float]:
    if duration < 5.0 or len(cuts) >= max(1, int(duration // 4.5)):
        return cuts[:15]
    target_segments = max(3, min(10, round(duration / 2.6)))
    step = round(duration / target_segments, 1)
    merged = list(cuts)
    for k in range(1, target_segments):
        cand = round(k * step, 1)
        if 0.6 <= cand <= duration - 0.6 and all(abs(cand - ex) >= 0.9 for ex in merged):
            merged.append(cand)
    return sorted(merged)[:15]


def _detect_scene_cuts(video_file: Path, duration: float, sensitivity: str = "normal") -> list[float]:
    if not shutil.which("ffmpeg"):
        return []
    thresh = _SENSITIVITY_THRESHOLDS.get(sensitivity, 0.22)
    try:
        proc = subprocess.run(
            ["ffmpeg", "-nostdin", "-i", str(video_file), "-vf", f"select='gt(scene,{thresh})',showinfo", "-f", "null", "-"],
            capture_output=True, text=True, timeout=10, check=False, **win_popen_kwargs(),
        )
        raw_times = [round(float(m), 1) for m in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr or "")]
        cuts: list[float] = []
        for t in sorted(set(raw_times)):
            if 0.6 <= t <= duration - 0.6 and (not cuts or t - cuts[-1] >= 0.7):
                cuts.append(t)
        return _supplement_even_cuts(cuts, duration)
    except Exception:
        return []


def _slot_sfx_for_cut(idx: int, transition: str) -> str:
    _ = idx, transition
    return "none"


def _build_slot_item(
    idx: int, total: int, start_t: float, end_t: float, reference_frame: str = "",
    detected_transition: str = "", detected_sfx: str = "", source_video: str = "",
) -> dict[str, object]:
    _ = detected_sfx
    seg = round(max(0.5, end_t - start_t), 1)
    fallback_tr = "zoom" if idx == 0 else ("whip" if seg < 1.8 else ("crossfade" if idx % 2 == 1 else "cut"))
    transition = detected_transition or fallback_tr
    sfx = "none"
    motion = ("zoom_in", "zoom_out", "pulse", "zoom_in")[idx % 4]
    role = "Kanca / Giriş" if idx == 0 else ("Kapanış & Vurgu" if idx == total - 1 else f"Gelişme Sahnesi {idx}")
    st_2, en_2 = round(start_t, 2), round(end_t, 2)
    return {
        "slot_id": f"slot_{idx + 1}", "label": f"#{idx + 1} {role}",
        "media_type": "video" if source_video else ("video" if idx % 2 == 1 else "image"),
        "media_path": source_video, "start_sec": round(start_t, 1), "end_sec": round(end_t, 1),
        "layout": "fullscreen", "transition": transition, "motionEffect": motion,
        "keepTemplateAudio": True, "fitMode": "cover", "sfx": sfx, "sfxVolume": 0.8,
        "mediaOffsetSec": st_2 if source_video else 0.0, "source_start_sec": st_2, "source_end_sec": en_2,
        "scale": 100, "cropX": 50, "cropY": 50, "clipSpeed": 1.0, "clipVolume": 100,
        "reference_frame": reference_frame,
        "directive": f"9:16 dikey kurgu ({seg}s), {transition} geçişi ve {motion} kamera hareketi.",
        "prompt": "Cinematic vertical 9:16 shot, dramatic volumetric lighting, 8k photorealistic --ar 9:16 --v 6.0",
        "subtitle": "",
    }


def _extract_slot_reference_frame(video_file: Optional[Path], slot_id: str, start_t: float, end_t: float) -> str:
    if video_file is None or not shutil.which("ffmpeg"):
        return ""
    thumbs_dir = Path("cache_media/thumbs")
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = re.sub(r"[^a-zA-Z0-9._-]", "_", video_file.stem)[:32] or "clip"
    uid = hashlib.sha1(video_file.resolve().as_posix().encode("utf-8")).hexdigest()[:6]
    out_img = thumbs_dir / f"{safe_stem}_{uid}_{slot_id}.jpg"
    mid = max(0.1, round((start_t + end_t) / 2.0, 2))
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-ss", f"{mid:.2f}", "-i", str(video_file),
        "-frames:v", "1", "-vf", "scale=360:-1", "-q:v", "4", str(out_img),
    ]
    subprocess.run(cmd, capture_output=True, timeout=6, check=False, **win_popen_kwargs())
    return out_img.as_posix() if out_img.is_file() and out_img.stat().st_size > 100 else ""


def _extract_sample_frame_at(video_file: Path, out_img: Path, sec: float) -> bytes:
    cmd = ["ffmpeg", "-y", "-nostdin", "-ss", f"{max(0.1, sec):.2f}", "-i", str(video_file), "-frames:v", "1", "-q:v", "5", str(out_img)]
    subprocess.run(cmd, capture_output=True, timeout=6, check=False, **win_popen_kwargs())
    return out_img.read_bytes() if out_img.is_file() and out_img.stat().st_size > 100 else b""


def _extract_sample_frames(video_file: Optional[Path], dur: float) -> list[bytes]:
    if video_file is None or not shutil.which("ffmpeg"):
        return []
    with tempfile.TemporaryDirectory(prefix="hustler_dna_") as tmp:
        outs = [Path(tmp) / f"f_{i}.jpg" for i in range(3)]
        secs = [dur * r for r in (0.2, 0.5, 0.8)]
        with ThreadPoolExecutor(max_workers=3) as pool:
            raw = list(pool.map(_extract_sample_frame_at, [video_file] * 3, outs, secs))
    return [b for b in raw if b]


def _extract_slot_refs_parallel(vfile: Optional[Path], points: list[float]) -> list[str]:
    total = max(0, len(points) - 1)
    if total == 0:
        return []
    if vfile is None:
        return [""] * total
    sids = [f"slot_{i + 1}" for i in range(total)]
    starts, ends = points[:-1], points[1:]
    if total == 1:
        return [_extract_slot_reference_frame(vfile, sids[0], starts[0], ends[0])]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(_extract_slot_reference_frame, [vfile] * total, sids, starts, ends))


async def _analyze_frames_vision(frames: list[bytes], has_video: bool, has_audio: bool) -> tuple[int, str, bool]:
    dna = await analyze_frames_vision_v2(frames, has_video, has_audio)
    return (
        int(str(dna["detected_caption_y_pct"])),
        str(dna["caption_box_mode"]),
        bool(dna["has_burned_captions"]),
    )


def _classify_cut_signalstats(stderr: str) -> tuple[str, str]:
    yavgs = [float(x) for x in re.findall(r"signalstats\.YAVG=([0-9]+(?:\.[0-9]+)?)", stderr or "")]
    if not yavgs:
        return "", ""
    ydifs = [float(x) for x in re.findall(r"signalstats\.YDIF=([0-9]+(?:\.[0-9]+)?)", stderr or "")]
    if min(yavgs) <= 28.0:
        return "fade_black", "none"
    if ydifs and max(ydifs) >= 35.0:
        return "whip", "none"
    if (max(yavgs) - min(yavgs)) >= 24.0 or (ydifs and max(ydifs) >= 18.0):
        return "zoom", "none"
    return "cut", "none"


def _detect_cut_transition(video_file: Optional[Path], cut_sec: float) -> tuple[str, str]:
    res = analyze_cut_transitions(video_file, [cut_sec], cut_sec + 1.0) if video_file is not None else []
    if not res:
        return "", ""
    return str(res[0].get("transition") or ""), str(res[0].get("sfx") or "")


def _collect_vision_frames(slots: list[dict[str, object]], vfile: Optional[Path], dur: float) -> list[bytes]:
    valid_paths = [
        Path(str(s.get("reference_frame") or ""))
        for s in slots
        if str(s.get("reference_frame") or "") and Path(str(s.get("reference_frame") or "")).is_file()
    ]
    existing = [p for p in valid_paths if p.stat().st_size > 100]
    if existing:
        if len(existing) > 6:
            idxs = [round(i * (len(existing) - 1) / 5) for i in range(6)]
            existing = [existing[i] for i in idxs]
        return [p.read_bytes() for p in existing[:6]]
    return _extract_sample_frames(vfile, dur)


def _apply_vision_specs_to_slots(slots: list[dict[str, object]], specs: object) -> None:
    if not isinstance(specs, list):
        return
    mapping = (("layout", "layout"), ("motion", "motionEffect"), ("transition", "transition"), ("prompt", "prompt"))
    for idx, spec in enumerate(specs):
        if idx >= len(slots) or not isinstance(spec, dict):
            break
        for src_k, dst_k in mapping:
            if spec.get(src_k):
                slots[idx][dst_k] = spec[src_k]


def _deconstruct_with_meta(
    base_video_path: str, fallback_duration: float = 15.0, sensitivity: str = "normal"
) -> tuple[float, list[dict[str, object]], bool, Optional[Path], int, int, float, list[dict[str, object]]]:
    dur = max(6.0, fallback_duration)
    has_audio, w, h, fps = True, 1080, 1920, 30.0
    cuts: list[float] = []
    vfile = _resolve_video_file(base_video_path)
    if vfile is not None:
        dur, has_audio, w, h, fps = _probe_media_meta(vfile, dur)
        cuts = _detect_scene_cuts(vfile, dur, sensitivity=sensitivity)
    if not cuts:
        cuts = [round(min(3.0, dur * 0.25), 1), round(min(dur - 2.0, dur * 0.75), 1)]
    points = _split_large_gaps([0.0, *cuts, round(dur, 1)])
    refs = _extract_slot_refs_parallel(vfile, points)
    transitions = analyze_cut_transitions(vfile, points[1:-1], dur) if vfile is not None else []
    total = len(refs)
    src_vid = vfile.as_posix() if vfile is not None else ""
    slots: list[dict[str, object]] = []
    for i in range(total):
        tr_info = transitions[i - 1] if 0 < i and i - 1 < len(transitions) else {}
        slots.append(_build_slot_item(
            i, total, points[i], points[i + 1], reference_frame=refs[i],
            detected_transition=str(tr_info.get("transition") or ""),
            detected_sfx=str(tr_info.get("sfx") or ""), source_video=src_vid,
        ))
    return round(dur, 1), slots, has_audio, vfile, w, h, fps, transitions


def _apply_ocr_to_slots(
    slots: list[dict[str, object]], ocr_raw: object, eff_segs: list[TranscriptSegment]
) -> list[TranscriptSegment]:
    if eff_segs or not isinstance(ocr_raw, list):
        return eff_segs
    caps = [str(c).strip() for c in ocr_raw if str(c).strip()]
    if not caps:
        return eff_segs
    out_segs: list[TranscriptSegment] = []
    for idx, slot in enumerate(slots):
        txt = caps[idx % len(caps)]
        slot["subtitle"] = txt
        st, en = float(str(slot.get("start_sec", 0.0))), float(str(slot.get("end_sec", 1.0)))
        out_segs.append(TranscriptSegment(text=txt, start_sec=st, duration_sec=max(0.5, round(en - st, 2))))
    return out_segs


async def deconstruct_template_video_v2(
    base_video_path: str, fallback_duration: float = 15.0, narration: str = "",
    sensitivity: str = "normal", segments: Optional[list[TranscriptSegment]] = None,
) -> tuple[float, list[dict[str, object]], bool, dict[str, object], dict[str, object]]:
    dur, slots, has_audio, vfile, w, h, fps, transitions = _deconstruct_with_meta(
        base_video_path, fallback_duration, sensitivity=sensitivity
    )
    avg_cut = round(dur / max(1, len(slots)), 2)
    eff_segs = list(segments or [])
    if not eff_segs and narration.strip():
        eff_segs = [TranscriptSegment(text=narration.strip(), start_sec=0.0, duration_sec=max(1.0, dur))]
    seg_wpc = max(1, min(3, round(sum(len(s.text.split()) for s in eff_segs) / len(eff_segs)))) if eff_segs else (
        1 if avg_cut < 2.0 else (2 if avg_cut <= 3.5 else 3)
    )
    frames = _collect_vision_frames(slots, vfile, dur)
    vision = await analyze_frames_vision_v2(frames, vfile is not None, has_audio, width=w, height=h, fps=fps, slot_count=len(slots), words_per_cue=seg_wpc)
    _apply_vision_specs_to_slots(slots, vision.get("scene_specs"))
    eff_segs = _apply_ocr_to_slots(slots, vision.get("ocr_captions"), eff_segs)
    cut_durations = [round(max(0.5, float(str(s["end_sec"])) - float(str(s["start_sec"]))), 2) for s in slots]
    dna: dict[str, object] = {**compute_real_dna_metrics(cut_durations, transitions, eff_segs, vision), "has_audio": has_audio}
    words_per_cue = max(1, min(3, int(str(dna.get("words_per_cue") or seg_wpc)) or seg_wpc))
    has_burned = bool(vision.get("has_burned_captions", False))
    sub_style: dict[str, object] = {
        "font": vision["caption_font"], "size": vision.get("caption_size") or ("xl" if words_per_cue == 1 else "lg"),
        "color": vision["caption_color"], "yPct": vision["detected_caption_y_pct"],
        "bgMode": vision["caption_box_mode"], "words_per_cue": words_per_cue,
        "active_color": vision["caption_active_color"], "uppercase": vision["caption_uppercase"],
        "outline_px": vision["caption_outline_px"], "bg_alpha": vision["caption_bg_alpha"],
        "mask_source_caption": has_burned, "mask_mode": "delogo" if has_burned else "none",
        "mask_x_pct": vision.get("mask_x_pct", 10), "mask_w_pct": vision.get("mask_w_pct", 80),
        "mask_y_pct": vision["mask_y_pct"], "mask_height_pct": vision["mask_height_pct"],
    }
    return dur, slots, has_audio, dna, sub_style


def _split_large_gaps(points: list[float], max_gap: float = 6.0, target_seg: float = 3.5) -> list[float]:
    if len(points) < 2:
        return points
    out: list[float] = [points[0]]
    for end_pt in points[1:]:
        start_pt = out[-1]
        gap = end_pt - start_pt
        if gap > max_gap:
            chunks = max(2, round(gap / target_seg))
            step = gap / chunks
            for k in range(1, chunks):
                cand = round(start_pt + k * step, 1)
                if cand - out[-1] >= 0.6 and end_pt - cand >= 0.6:
                    out.append(cand)
        if end_pt > out[-1]:
            out.append(end_pt)
    return out


def deconstruct_template_video(
    base_video_path: str, fallback_duration: float = 15.0, sensitivity: str = "normal"
) -> tuple[float, list[dict[str, object]], bool]:
    dur, slots, has_audio, *_ = _deconstruct_with_meta(base_video_path, fallback_duration, sensitivity=sensitivity)
    return dur, slots, has_audio


def default_template_slots(duration_sec: float) -> list[dict[str, object]]:
    return deconstruct_template_video("", duration_sec)[1]


def build_template_cues(narration: str, duration_sec: float) -> list[dict[str, object]]:
    raw_parts = [p.strip() for p in re.split(r"[.!?\n]+", narration) if p.strip()]
    chunks: list[str] = []
    for part in raw_parts:
        words = part.split()
        chunks.extend([part] if len(words) <= 10 else (" ".join(words[k : k + 7]) for k in range(0, len(words), 7)))
    if not chunks:
        chunks = [narration.strip() or "Kanca ve ana kurgu metni."]
    total_words = max(1, sum(max(1, len(c.split())) for c in chunks))
    cues: list[dict[str, object]] = []
    cursor = 0.0
    for idx, chunk in enumerate(chunks):
        span = round((max(1, len(chunk.split())) / total_words) * duration_sec, 1)
        end_t = round(min(duration_sec, max(cursor + 0.5, cursor + span)), 1) if idx < len(chunks) - 1 else round(max(cursor + 0.5, duration_sec), 1)
        cues.append({"index": idx + 1, "start_sec": round(cursor, 1), "end_sec": end_t, "text": chunk})
        cursor = end_t
    return cues


def _cue_words_for_span(text: str, start_sec: float, end_sec: float) -> list[dict[str, object]]:
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    span = max(0.08 * len(words), end_sec - start_sec)
    weights = [_word_weight(w) for w in words]
    w_sum, cur, out = max(1.0, sum(weights)), float(start_sec), []
    for idx, (w, wv) in enumerate(zip(words, weights)):
        ws = round(cur, 3)
        cur += (wv / w_sum) * span
        we = round(end_sec, 3) if idx == len(words) - 1 else round(max(ws + 0.05, cur), 3)
        out.append({"w": w, "s": ws, "e": we})
    return out


def align_transcript_to_slots(
    slots: list[dict[str, object]], segments: list[TranscriptSegment], transcript_text: str, dur: float,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    if not slots:
        return slots, build_template_cues(transcript_text, dur)
    if not segments:
        words, cues, cursor_w = transcript_text.split(), [], 0
        total_w = len(words)
        span_total = max(0.1, sum(max(0.5, float(str(s.get("end_sec", 0.0))) - float(str(s.get("start_sec", 0.0)))) for s in slots))
        for i, s in enumerate(slots):
            st, en = float(str(s.get("start_sec", 0.0))), float(str(s.get("end_sec", round(dur, 1))))
            share = round(((en - st) / span_total) * total_w) if i < len(slots) - 1 else total_w - cursor_w
            part = " ".join(words[cursor_w : cursor_w + max(0, share)]).strip()
            cursor_w += max(0, share)
            s["subtitle"] = part
            txt = part or "..."
            cues.append({"index": i + 1, "start_sec": st, "end_sec": en, "text": txt, "words": _cue_words_for_span(txt, st, en)})
        return slots, cues
    buckets: list[list[str]] = [[] for _ in slots]
    for seg in segments:
        seg_mid, best_i, best_ov = seg.start_sec + (seg.duration_sec / 2.0), 0, -1.0
        for i, s in enumerate(slots):
            st, en = float(str(s.get("start_sec", 0.0))), float(str(s.get("end_sec", dur)))
            if st <= seg_mid <= en:
                best_i = i
                break
            ov = min(en, seg.start_sec + seg.duration_sec) - max(st, seg.start_sec)
            if ov > best_ov:
                best_ov, best_i = ov, i
        buckets[best_i].append(seg.text)
    for i, s in enumerate(slots):
        s["subtitle"] = " ".join(buckets[i]).strip()
    cues = [
        {
            "index": i + 1, "start_sec": seg.start_sec, "end_sec": round(seg.start_sec + seg.duration_sec, 3),
            "text": seg.text, "words": _cue_words_for_span(seg.text, seg.start_sec, round(seg.start_sec + seg.duration_sec, 3)),
        }
        for i, seg in enumerate(segments)
    ]
    return slots, cues
