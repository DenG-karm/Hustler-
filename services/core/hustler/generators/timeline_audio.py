from __future__ import annotations

from collections.abc import Callable
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec, SlotClip

_DEFAULT_NULL_AUDIO = "anullsrc=r=44100:cl=stereo"


def add_broll_clip_audio(
    inputs: list[str],
    filters: list[str],
    slots: list[SlotClip],
    mix: AudioMixSpec,
    fmt: str,
    has_audio_fn: Callable[[str], bool],
    image_suffixes: frozenset[str],
    speed_fn: Callable[[float], tuple[float, bool]],
) -> str | None:
    """B-Roll modunda ses akışı olan video slotlarının sesini sıralı [tpl] yatağına birleştirir."""
    probe_cache: dict[str, bool] = {}
    has_any = False
    for s in slots:
        path = s.media[0] if s.media else ""
        if not path or PurePath(path).suffix.lower() in image_suffixes or not Path(path).is_file():
            continue
        if path not in probe_cache:
            probe_cache[path] = has_audio_fn(path)
        if probe_cache[path] and s.keep_template_audio and s.clip_volume > 0:
            has_any = True
    if not has_any:
        return None

    seg_labels: list[str] = []
    for i, s in enumerate(slots):
        lbl = f"ba{i}"
        seg_dur = s.duration
        path = s.media[0] if s.media else ""
        if path and probe_cache.get(path, False) and s.keep_template_audio and s.clip_volume > 0:
            c_spd, has_c_spd = speed_fn(s.clip_speed)
            in_len = round(seg_dur * c_spd, 3) if has_c_spd else seg_dur
            opts = (["-ss", f"{s.media_offset_sec:.3f}"] if s.media_offset_sec > 0.0 else []) + [
                "-stream_loop", "-1", "-t", f"{in_len:.3f}", "-i", path,
            ]
            inputs.extend(opts)
            a_idx = inputs.count("-i") - 1
            vol = max(0.0, min(2.0, (s.clip_volume / 100.0) * mix.template_volume))
            tempo = f",atempo={c_spd:.2f}" if has_c_spd else ""
            filters.append(f"[{a_idx}:a]volume={vol:.2f}{tempo},atrim=duration={seg_dur:.3f},asetpts=PTS-STARTPTS,{fmt}[{lbl}]")
        else:
            filters.append(f"{_DEFAULT_NULL_AUDIO},atrim=duration={seg_dur:.3f},asetpts=PTS-STARTPTS,{fmt}[{lbl}]")
        seg_labels.append(f"[{lbl}]")

    vocal_cut = ",pan=stereo|c0=c0-c1|c1=c1-c0,highpass=f=120" if mix.suppress_vocals else ""
    filters.append(f"{''.join(seg_labels)}concat=n={len(seg_labels)}:v=0:a=1{vocal_cut},{fmt}[tpl]")
    return "tpl"
