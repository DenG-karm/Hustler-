"""Stüdyo şablonu için 4-katmanlı slot, BGM, geçiş SFX ve altyazı maskesi derleyicisi.

B-Roll modu: slot klipleri sırayla birleşir, slot geçişleri xfade ile uygulanır.
Blueprint modu: referans video tabandır, medyası olan slotlar kendi zaman aralıklarında üstüne biner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path, PurePath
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
from services.core.hustler.generators.sfx_synthesizer import ensure_sfx_pack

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

# Hareket adı -> zoompan z ifadesi ve x/y ifadeleri.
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
    fit_mode: str = "cover"
    media_b: str = ""
    sfx: str = "none"
    sfx_volume: float = 0.8
    media_offset_sec: float = 0.0

    @property
    def duration(self) -> float:
        return max(MIN_CLIP_SEC, round(self.end_sec - self.start_sec, 3))


@dataclass(frozen=True)
class AudioMixSpec:
    """Şablon sesi, seslendirme, bağımsız BGM ve geçiş SFX karışım spesifikasyonu."""

    template_volume: float = 0.8
    voice_volume: float = 1.0
    duck: bool = True
    template_available: bool = False
    speed: float = 1.0
    bgm_path: str = ""
    bgm_volume: float = 0.35
    sfx_volume: float = 0.8
    duck_level: float = 0.2
    suppress_vocals: bool = False
    bgm_offset_sec: float = 0.0
    bgm_fade_in: float = 0.4
    bgm_fade_out: float = 0.8
    mask_source_caption: bool = False
    caption_y_pct: int = 78


def _speed_params(speed: float) -> tuple[float, bool]:
    spd = max(0.5, min(2.0, float(speed)))
    return spd, abs(spd - 1.0) >= 1e-3


@dataclass
class _Plan:
    inputs: list[str] = field(default_factory=list)
    filters: list[str] = field(default_factory=list)
    base_idx: int = -1

    def add_input(self, path: str, length: float, fps: int, offset_sec: float = 0.0) -> int:
        is_img = PurePath(path).suffix.lower() in IMAGE_SUFFIXES
        if is_img:
            opts = ["-framerate", str(fps), "-loop", "1"]
        else:
            opts = (["-ss", f"{offset_sec:.3f}"] if offset_sec > 0.0 else []) + ["-stream_loop", "-1"]
        self.inputs.extend([*opts, "-t", f"{length:.3f}", "-i", path])
        return self.input_count() - 1

    def add_looped_audio(self, path: str, length: float, offset_sec: float = 0.0) -> int:
        opts = (["-ss", f"{offset_sec:.3f}"] if offset_sec > 0.0 else []) + ["-stream_loop", "-1", "-t", f"{length:.3f}", "-i", path]
        self.inputs.extend(opts)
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

    def _fit(self, src: str, w: int, h: int, fit_mode: str = "cover") -> str:
        if fit_mode == "contain":
            return (
                f"{src}scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=#07090E,setsar=1,fps={self.fps}"
            )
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

    def _split_clip(self, plan: _Plan, slot: SlotClip, out: str, length: float) -> str:
        w, half = self.width, self.height // 2
        path_a = slot.media[0] if slot.media else ""
        path_b = slot.media_b or (slot.media[1] if len(slot.media) > 1 else "")
        top = (
            self._fit(f"[{plan.add_input(path_a, length, self.fps, slot.media_offset_sec)}:v]", w, half, slot.fit_mode)
            if path_a
            else self._black(w, half, length)
        )
        bottom = (
            self._fit(f"[{plan.add_input(path_b, length, self.fps, slot.media_offset_sec)}:v]", w, half, slot.fit_mode)
            if path_b
            else self._black(w, half, length)
        )
        plan.filters += [f"{top}[{out}t]", f"{bottom}[{out}b]", f"[{out}t][{out}b]vstack=inputs=2,format=yuv420p[{out}]"]
        return out

    def _clip(self, plan: _Plan, slot: SlotClip, idx: int, length: float) -> str:
        """Bir slot için tam kare (WxH) klip üretir ve etiketini döner."""
        w, h, out = self.width, self.height, f"c{idx}"
        if slot.layout == "split_vertical":
            return self._split_clip(plan, slot, out, length)
        refs = [plan.add_input(p, length, self.fps, slot.media_offset_sec) for p in slot.media[:1]]
        base = self._fit(f"[{refs[0]}:v]", w, h, slot.fit_mode) if refs else self._black(w, h, length)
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
            if not s.media and not s.media_b:
                continue
            clip = self._clip(plan, s, i, s.duration)
            shifted, out = f"s{i}", f"o{i}"
            plan.filters.append(f"[{clip}]setpts=PTS-STARTPTS+{s.start_sec:.3f}/TB[{shifted}]")
            plan.filters.append(
                f"[{acc}][{shifted}]overlay=enable='between(t,{s.start_sec:.3f},{s.end_sec:.3f})':eof_action=pass[{out}]"
            )
            acc = out
        return acc

    def _add_template_audio(self, plan: _Plan, mix: AudioMixSpec, slots: list[SlotClip], fmt: str) -> str | None:
        if not mix.template_available or plan.base_idx < 0:
            return None
        muted = "+".join(f"between(t,{s.start_sec:.3f},{s.end_sec:.3f})" for s in slots if not s.keep_template_audio)
        gate = f",volume='if({muted},0,1)':eval=frame" if muted else ""
        vocal_cut = ",pan=stereo|c0=c0-c1|c1=c1-c0,highpass=f=120" if mix.suppress_vocals else ""
        plan.filters.append(f"[{plan.base_idx}:a]volume={mix.template_volume:.2f}{gate}{vocal_cut},{fmt}[tpl]")
        return "tpl"

    def _add_bgm_audio(self, plan: _Plan, mix: AudioMixSpec, total_sec: float, fmt: str) -> str | None:
        if not mix.bgm_path or mix.bgm_volume <= 0.0 or not Path(mix.bgm_path).is_file():
            return None
        bgm_idx = plan.add_looped_audio(mix.bgm_path, total_sec, mix.bgm_offset_sec)
        parts = [f"volume={mix.bgm_volume:.2f}"]
        if mix.bgm_fade_in > 0.0:
            parts.append(f"afade=t=in:st=0:d={min(mix.bgm_fade_in, total_sec):.2f}")
        if mix.bgm_fade_out > 0.0 and total_sec > mix.bgm_fade_out:
            st = max(0.0, total_sec - mix.bgm_fade_out)
            parts.append(f"afade=t=out:st={st:.2f}:d={mix.bgm_fade_out:.2f}")
        parts.append(fmt)
        plan.filters.append(f"[{bgm_idx}:a]{','.join(parts)}[bgm]")
        return "bgm"

    def _add_sfx_branches(self, plan: _Plan, mix: AudioMixSpec, slots: list[SlotClip], fmt: str) -> list[str]:
        candidates = [s for s in slots if s.start_sec > 0.0 and s.sfx and s.sfx != "none"]
        if not candidates or mix.sfx_volume <= 0.0:
            return []
        pack = ensure_sfx_pack()
        labels: list[str] = []
        for idx, slot in enumerate(candidates):
            wav = pack.get(slot.sfx)
            if wav is None or not wav.is_file():
                continue
            sfx_idx = plan.input_count()
            plan.inputs.extend(["-i", wav.as_posix()])
            delay_ms = max(0, int(round(slot.start_sec * 1000)))
            vol = max(0.0, min(2.0, slot.sfx_volume * mix.sfx_volume))
            lbl = f"sfx{idx}"
            plan.filters.append(f"[{sfx_idx}:a]adelay={delay_ms}|{delay_ms},volume={vol:.2f},{fmt}[{lbl}]")
            labels.append(lbl)
        return labels

    def _mix_bed_and_voice(
        self, plan: _Plan, voice_idx: int, mix: AudioMixSpec, tpl_lbl: str | None, bgm_lbl: str | None, fmt: str
    ) -> str:
        beds = [lbl for lbl in (tpl_lbl, bgm_lbl) if lbl is not None]
        voice_chain = f"[{voice_idx}:a]volume={mix.voice_volume:.2f},{fmt}"
        if not beds:
            plan.filters.append(f"{voice_chain}[premix]")
            return "premix"
        if len(beds) == 2:
            plan.filters.append(f"[{beds[0]}][{beds[1]}]amix=inputs=2:duration=longest:dropout_transition=0,volume=2[bed]")
            bed_ref = "[bed]"
        else:
            bed_ref = f"[{beds[0]}]"
        mixer = "amix=inputs=2:duration=longest:dropout_transition=0,volume=2"
        if mix.duck:
            ratio = max(2, min(20, round(1.0 / max(0.1, float(mix.duck_level)))))
            plan.filters += [
                f"{voice_chain},asplit=2[vmix][vsc]",
                f"{bed_ref}[vsc]sidechaincompress=threshold=0.03:ratio={ratio}:attack=20:release=300[ducked]",
                f"[ducked][vmix]{mixer}[premix]",
            ]
        else:
            plan.filters += [f"{voice_chain}[vmix]", f"{bed_ref}[vmix]{mixer}[premix]"]
        return "premix"

    def _audio(self, plan: _Plan, voice_idx: int, mix: AudioMixSpec, slots: list[SlotClip], total_sec: float) -> str:
        spd, has_spd = _speed_params(mix.speed)
        fmt = "aformat=sample_rates=44100:channel_layouts=stereo"
        tpl_lbl = self._add_template_audio(plan, mix, slots, fmt)
        bgm_lbl = self._add_bgm_audio(plan, mix, total_sec, fmt)
        sfx_lbls = self._add_sfx_branches(plan, mix, slots, fmt)

        if tpl_lbl is None and bgm_lbl is None and not sfx_lbls:
            if mix.voice_volume == 1.0 and not has_spd:
                return f"{voice_idx}:a"
            af = ([f"volume={mix.voice_volume:.2f}"] if mix.voice_volume != 1.0 else []) + ([f"atempo={spd:.2f}"] if has_spd else [])
            plan.filters.append(f"[{voice_idx}:a]{','.join(af)}[aout]")
            return "[aout]"

        base_mix = self._mix_bed_and_voice(plan, voice_idx, mix, tpl_lbl, bgm_lbl, fmt)
        tempo_sfx = f",atempo={spd:.2f}" if has_spd else ""
        if not sfx_lbls:
            plan.filters.append(f"[{base_mix}]anull{tempo_sfx}[aout]" if has_spd else f"[{base_mix}]acopy[aout]")
            return "[aout]"
        all_inputs = f"[{base_mix}]" + "".join(f"[{lbl}]" for lbl in sfx_lbls)
        gain = 1.0 + len(sfx_lbls) * 0.2
        plan.filters.append(
            f"{all_inputs}amix=inputs={1 + len(sfx_lbls)}:duration=first:dropout_transition=0,volume={gain:.2f}{tempo_sfx}[aout]"
        )
        return "[aout]"

    def _apply_video_post(self, plan: _Plan, last: str, ass_path: str, mode: Mode, base_video: str, mix: AudioMixSpec) -> None:
        spd, has_spd = _speed_params(mix.speed)
        v_spd = f",setpts=PTS/{spd:.3f}" if has_spd else ""
        mask_fx = ""
        if mode == "blueprint" and base_video and mix.mask_source_caption:
            y_norm = max(0.0, min(0.86, (max(10, min(95, int(mix.caption_y_pct))) / 100.0) - 0.07))
            mask_fx = f"drawbox=x=0:y=ih*{y_norm:.3f}:w=iw:h=ih*0.14:color=black@0.86:t=fill,"
        plan.filters.append(f"[{last}]{mask_fx}ass='{escape_ass_path(ass_path)}'{v_spd}[out_v]")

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
        last = self._blueprint(plan, slots, base_video, total_sec) if (mode == "blueprint" and base_video) else self._broll(plan, slots)
        self._apply_video_post(plan, last, ass_path, mode, base_video, mix)
        plan.inputs.extend(["-i", audio_path])
        audio_map = self._audio(plan, plan.input_count() - 1, mix, slots, total_sec)
        GraphValidator.validate_graph(plan.filters, ["[out_v]", audio_map])
        spd, has_spd = _speed_params(mix.speed)
        out_sec = total_sec / spd if has_spd else total_sec
        return [
            "ffmpeg", "-y", *plan.inputs,
            "-filter_complex", ";".join(plan.filters),
            "-map", "[out_v]", "-map", audio_map,
            *VIDEO_ENCODER_ARGS[self.encoder],
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{out_sec:.3f}", output_path,
        ]
