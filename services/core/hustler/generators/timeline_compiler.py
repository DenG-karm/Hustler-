"""Stüdyo şablonu için slot zaman çizelgesinden FFmpeg komutu üretir (Faz 4C).

B-Roll modu: slot klipleri sırayla birleşir, slot geçişleri xfade ile uygulanır.
Blueprint modu: referans video tabandır, medyası olan slotlar kendi zaman aralıklarında üstüne biner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePath
import shutil
import subprocess
from typing import Literal

from services.core.hustler.domain.models.profile import RenderProfile
from services.core.hustler.generators.ffmpeg_compiler import (
    DRAFT_ENCODER,
    SOFTWARE_ENCODER,
    VIDEO_ENCODER_ARGS,
)
from services.core.hustler.generators.graph_validator import GraphValidator

IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})
MIN_CLIP_SEC = 0.5

# Stüdyo geçiş adı -> (xfade adı, süre sn). shortcut: 'cut' 1 kare fade olarak çizilir (xfade süre>0 ister).
XFADE_MAP: dict[str, tuple[str, float]] = {
    "cut": ("fade", 0.04),
    "crossfade": ("fade", 0.5),
    "fade_black": ("fadeblack", 0.6),
    "whip": ("slideleft", 0.25),
    "whip_left": ("slideleft", 0.25),
    "whip_right": ("slideright", 0.25),
    "zoom": ("zoomin", 0.4),
    "pop": ("circleopen", 0.3),
    "slide_up": ("slideup", 0.35),
    "loop_seam": ("fade", 0.3),
}
DEFAULT_XFADE: tuple[str, float] = ("fade", 0.4)

# Hareket adı -> zoompan z ifadesi ve x ifadesi (on = çıkış kare no, d=1 ile hem video hem döngülü görsel çalışır).
_CENTER_X = "iw/2-(iw/zoom/2)"
_CENTER_Y = "ih/2-(ih/zoom/2)"
ZOOMPAN_MAP: dict[str, tuple[str, str, str]] = {
    "zoom_in": ("min(1+0.0015*on,1.2)", _CENTER_X, _CENTER_Y),
    "push_in": ("min(1+0.0008*on,1.12)", _CENTER_X, _CENTER_Y),
    "slow_zoom": ("min(1+0.0004*on,1.1)", _CENTER_X, _CENTER_Y),
    "zoom_out": ("max(1.2-0.0015*on,1)", _CENTER_X, _CENTER_Y),
    "pull_out": ("max(1.12-0.0008*on,1)", _CENTER_X, _CENTER_Y),
    "pulse": ("1.04+0.02*sin(on/5)", _CENTER_X, _CENTER_Y),
    "slide_left": ("1.1", "(iw-iw/zoom)*(1-min(on/90,1))", _CENTER_Y),
    "slide_right": ("1.1", "(iw-iw/zoom)*min(on/90,1)", _CENTER_Y),
    "parallax": ("1.06", _CENTER_X, "(ih-ih/zoom)*min(on/120,1)"),
}
EQ_MAP: dict[str, str] = {
    "hud_scan": "eq=contrast=1.2:saturation=1.4",
    "hud_glow": "eq=brightness=0.06:saturation=1.2",
}

Mode = Literal["blueprint", "broll"]


@dataclass(frozen=True)
class SlotClip:
    start_sec: float
    end_sec: float
    layout: str = "fullscreen"
    transition: str = "crossfade"
    motion: str = "none"
    media: tuple[str, ...] = ()
    keep_template_audio: bool = True

    @property
    def duration(self) -> float:
        return max(MIN_CLIP_SEC, round(self.end_sec - self.start_sec, 3))


@dataclass(frozen=True)
class AudioMixSpec:
    """Şablon (referans video) sesi ile seslendirme karışımı. Seviyeler 0..1 aralığındadır."""

    template_volume: float = 0.8
    voice_volume: float = 1.0
    duck: bool = True
    template_available: bool = False


@dataclass
class _Plan:
    inputs: list[str] = field(default_factory=list)
    filters: list[str] = field(default_factory=list)
    base_idx: int = -1

    def add_input(self, path: str, length: float, fps: int) -> int:
        opts = ["-framerate", str(fps), "-loop", "1"] if PurePath(path).suffix.lower() in IMAGE_SUFFIXES else ["-stream_loop", "-1"]
        self.inputs.extend([*opts, "-t", f"{length:.3f}", "-i", path])
        return self.input_count() - 1

    def input_count(self) -> int:
        return self.inputs.count("-i")


def escape_ass_path(path: str) -> str:
    if "\x00" in path or "\r" in path or "\n" in path:
        raise ValueError("Geçersiz altyazı dosya yolu")
    escaped = path.replace("\\", "/")
    escaped = escaped.replace(":", r"\:")
    escaped = escaped.replace("'", r"\'")
    escaped = escaped.replace(";", r"\;")
    escaped = escaped.replace(",", r"\,")
    escaped = escaped.replace("[", r"\[")
    return escaped.replace("]", r"\]")


def has_audio_stream(path: str) -> bool:
    """ffprobe ile ilk ses akışının varlığını denetler; ffprobe yoksa güvenli tarafta kalıp False döner."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return False
    res = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", path],
        capture_output=True, text=True, timeout=15, check=False,
    )
    return res.stdout.strip() == "audio"


class TimelineCompiler:
    def __init__(self, profile: RenderProfile = RenderProfile.FINAL, fps: int = 30, encoder: str | None = None) -> None:
        draft = profile == RenderProfile.DRAFT
        self.width, self.height = (540, 960) if draft else (1080, 1920)
        self.fps = fps
        self.encoder = encoder if encoder in VIDEO_ENCODER_ARGS else (DRAFT_ENCODER if draft else SOFTWARE_ENCODER)

    def _fit(self, src: str, w: int, h: int) -> str:
        return f"{src}scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={self.fps}"

    def _motion(self, motion: str, w: int, h: int) -> str:
        if motion in EQ_MAP:
            return "," + EQ_MAP[motion]
        spec = ZOOMPAN_MAP.get(motion)
        if spec is None:
            return ""
        z, x, y = spec
        return f",zoompan=z='{z}':x='{x}':y='{y}':d=1:s={w}x{h}:fps={self.fps}"

    def _black(self, w: int, h: int, length: float) -> str:
        return f"color=c=black:s={w}x{h}:r={self.fps}:d={length:.3f}"

    def _clip(self, plan: _Plan, slot: SlotClip, idx: int, length: float) -> str:
        """Bir slot için tam kare (WxH) klip üretir ve etiketini döner."""
        w, h, out = self.width, self.height, f"c{idx}"
        split = slot.layout == "split_vertical"
        refs = [plan.add_input(p, length, self.fps) for p in (slot.media[:2] if split else slot.media[:1])]
        if split:
            half = h // 2
            top = self._fit(f"[{refs[0]}:v]", w, half) if refs else self._black(w, half, length)
            bottom = self._fit(f"[{refs[1]}:v]", w, half) if len(refs) > 1 else self._black(w, half, length)
            plan.filters += [f"{top}[{out}t]", f"{bottom}[{out}b]", f"[{out}t][{out}b]vstack=inputs=2,format=yuv420p[{out}]"]
            return out
        base = self._fit(f"[{refs[0]}:v]", w, h) if refs else self._black(w, h, length)
        if slot.layout == "center_overlay":
            card = "drawbox=x=iw*0.075:y=ih*0.4:w=iw*0.85:h=ih*0.2:color=black@0.8:t=fill,drawbox=x=iw*0.075:y=ih*0.4:w=iw*0.85:h=ih*0.2:color=white@0.25:t=3"
            plan.filters.append(f"{base},boxblur=20:2,eq=brightness=-0.25,{card},format=yuv420p[{out}]")
        else:
            plan.filters.append(f"{base}{self._motion(slot.motion, w, h)},format=yuv420p[{out}]")
        return out

    def _broll(self, plan: _Plan, slots: list[SlotClip]) -> str:
        trans = [XFADE_MAP.get(s.transition, DEFAULT_XFADE) for s in slots]
        lengths = [s.duration + (trans[i + 1][1] if i + 1 < len(slots) else 0.0) for i, s in enumerate(slots)]
        labels = [self._clip(plan, s, i, lengths[i]) for i, s in enumerate(slots)]
        acc, acc_len = labels[0], lengths[0]
        for i in range(1, len(slots)):
            name, td = trans[i]
            out = f"x{i}"
            plan.filters.append(f"[{acc}][{labels[i]}]xfade=transition={name}:duration={td}:offset={acc_len - td:.3f}[{out}]")
            acc, acc_len = out, acc_len + lengths[i] - td
        return acc

    def _blueprint(self, plan: _Plan, slots: list[SlotClip], base: str, total: float) -> str:
        base_idx = plan.add_input(base, total, self.fps)
        plan.base_idx = base_idx
        plan.filters.append(f"{self._fit(f'[{base_idx}:v]', self.width, self.height)},format=yuv420p[bg]")
        acc = "bg"
        for i, s in enumerate(slots):
            if not s.media:
                continue
            clip = self._clip(plan, s, i, s.duration)
            shifted, out = f"s{i}", f"o{i}"
            plan.filters.append(f"[{clip}]setpts=PTS-STARTPTS+{s.start_sec:.3f}/TB[{shifted}]")
            plan.filters.append(
                f"[{acc}][{shifted}]overlay=enable='between(t,{s.start_sec:.3f},{s.end_sec:.3f})':eof_action=pass[{out}]"
            )
            acc = out
        return acc

    def _audio(self, plan: _Plan, voice_idx: int, mix: AudioMixSpec, slots: list[SlotClip]) -> str:
        if not mix.template_available or plan.base_idx < 0:
            if mix.voice_volume == 1.0:
                return f"{voice_idx}:a"
            plan.filters.append(f"[{voice_idx}:a]volume={mix.voice_volume:.2f}[aout]")
            return "[aout]"
        fmt = "aformat=sample_rates=44100:channel_layouts=stereo"
        muted = "+".join(f"between(t,{s.start_sec:.3f},{s.end_sec:.3f})" for s in slots if not s.keep_template_audio)
        gate = f",volume='if({muted},0,1)':eval=frame" if muted else ""
        plan.filters.append(f"[{plan.base_idx}:a]volume={mix.template_volume:.2f}{gate},{fmt}[tpl]")
        voice = f"[{voice_idx}:a]volume={mix.voice_volume:.2f},{fmt}"
        mixer = "amix=inputs=2:duration=longest:dropout_transition=0,volume=2"
        if mix.duck:
            plan.filters += [
                f"{voice},asplit=2[vmix][vsc]",
                "[tpl][vsc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[ducked]",
                f"[ducked][vmix]{mixer}[aout]",
            ]
        else:
            plan.filters += [f"{voice}[vmix]", f"[tpl][vmix]{mixer}[aout]"]
        return "[aout]"

    def build(
        self,
        slots: list[SlotClip],
        audio_path: str,
        ass_path: str,
        output_path: str,
        total_sec: float,
        mode: Mode = "blueprint",
        base_video: str = "",
        mix: AudioMixSpec = AudioMixSpec(),
    ) -> list[str]:
        if not slots:
            raise ValueError("En az bir slot gerekir.")
        plan = _Plan()
        if mode == "blueprint" and base_video:
            last = self._blueprint(plan, slots, base_video, total_sec)
        else:
            last = self._broll(plan, slots)
        plan.filters.append(f"[{last}]ass='{escape_ass_path(ass_path)}'[out_v]")
        plan.inputs.extend(["-i", audio_path])
        audio_map = self._audio(plan, plan.input_count() - 1, mix, slots)
        GraphValidator.validate_graph(plan.filters, ["[out_v]", audio_map])
        return [
            "ffmpeg", "-y", *plan.inputs,
            "-filter_complex", ";".join(plan.filters),
            "-map", "[out_v]", "-map", audio_map,
            *VIDEO_ENCODER_ARGS[self.encoder],
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{total_sec:.3f}", output_path,
        ]
