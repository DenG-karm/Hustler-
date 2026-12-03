"""Stüdyo şablonu için 4-katmanlı B-Roll slot, klip sesi, BGM ve altyazı maskesi derleyicisi."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path, PurePath
import shutil
import subprocess
from typing import Literal

from services.core.hustler.domain.models.profile import RenderProfile
from services.core.hustler.generators.ffmpeg_compiler import DRAFT_ENCODER, SOFTWARE_ENCODER, VIDEO_ENCODER_ARGS
from services.core.hustler.generators.graph_validator import GraphValidator
from services.core.hustler.generators.timeline_audio import add_broll_clip_audio
from services.core.hustler.infrastructure.win_proc import win_popen_kwargs
from services.core.hustler.services.caption_band_detector import build_caption_cleanup_steps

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


def clamp_int_range(raw: object, lo: int, hi: int, default: int) -> int:
    """Tamsayı alanı güvenli şekilde [lo, hi] aralığına sıkıştırır."""
    if isinstance(raw, bool):
        return default
    try:
        val = float(raw) if isinstance(raw, (int, float)) else float(str(raw))
        if not math.isfinite(val):
            return default
        return max(lo, min(hi, int(round(val))))
    except (TypeError, ValueError, OverflowError):
        return default


def clamp_crop_x(raw: object) -> int:
    """Kadraj odak yüzdesini güvenli şekilde [0, 100] aralığına sıkıştırır."""
    return clamp_int_range(raw, 0, 100, 50)


def clamp_clip_speed(raw: object) -> float:
    """Klip oynatma hızını güvenli şekilde [0.5, 2.0] aralığına sıkıştırır."""
    if isinstance(raw, bool):
        return 1.0
    try:
        val = float(raw) if isinstance(raw, (int, float)) else float(str(raw))
        return max(0.5, min(2.0, round(val, 2))) if math.isfinite(val) else 1.0
    except (TypeError, ValueError, OverflowError):
        return 1.0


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
    crop_x: int = 50
    source_start_sec: float = 0.0
    source_end_sec: float = 0.0
    scale: int = 100
    crop_y: int = 50
    clip_speed: float = 1.0
    clip_volume: int = 100

    @property
    def duration(self) -> float:
        return max(MIN_CLIP_SEC, round(self.end_sec - self.start_sec, 3))


def slot_clip_from_dict(s: dict[str, object], fallback_sec: float, valid_layouts: frozenset[str]) -> SlotClip:
    return SlotClip(
        start_sec=float(str(s.get("start_sec", 0.0))),
        end_sec=float(str(s.get("end_sec", fallback_sec))),
        layout=str(s.get("layout")) if s.get("layout") in valid_layouts else "fullscreen",
        transition=str(s.get("transition") or "crossfade"),
        motion=str(s.get("motionEffect") or "none"),
        keep_template_audio=s.get("keepTemplateAudio") is not False,
        fit_mode="contain" if s.get("fitMode") == "contain" else "cover",
        media=(str(s.get("media_path") or ""),) if str(s.get("media_path") or "") else (),
        media_b=str(s.get("media_path_b") or ""),
        sfx=str(s.get("sfx") or "none"),
        sfx_volume=float(str(s.get("sfxVolume", 0.8))),
        media_offset_sec=max(0.0, float(str(s.get("mediaOffsetSec", 0.0)))),
        crop_x=clamp_crop_x(s.get("cropX", 50)),
        source_start_sec=max(0.0, float(str(s.get("source_start_sec", 0.0)))),
        source_end_sec=max(0.0, float(str(s.get("source_end_sec", 0.0)))),
        scale=clamp_int_range(s.get("scale", 100), 100, 220, 100),
        crop_y=clamp_crop_x(s.get("cropY", 50)),
        clip_speed=clamp_clip_speed(s.get("clipSpeed", 1.0)),
        clip_volume=clamp_int_range(s.get("clipVolume", 100), 0, 150, 100),
    )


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
    mask_mode: str = "delogo"
    caption_y_pct: int = 78
    mask_x_pct: int | None = None
    mask_w_pct: int | None = None
    mask_y_pct: int | None = None
    mask_height_pct: int | None = None


def _speed_params(speed: float) -> tuple[float, bool]:
    spd = max(0.5, min(2.0, float(speed)))
    return spd, abs(spd - 1.0) >= 1e-3


@dataclass
class _Plan:
    inputs: list[str] = field(default_factory=list)
    filters: list[str] = field(default_factory=list)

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
    for ch in (":", "'", ";", ",", "[", "]"):
        escaped = escaped.replace(ch, f"\\{ch}")
    return escaped


def has_audio_stream(path: str) -> bool:
    """ffprobe ile ilk ses akışının varlığını denetler; ffprobe yoksa güvenli tarafta kalıp False döner."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return False
    res = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", path],
        capture_output=True, text=True, timeout=15, check=False, **win_popen_kwargs(),
    )
    return res.stdout.strip() == "audio"


class TimelineCompiler:
    def __init__(self, profile: RenderProfile = RenderProfile.FINAL, fps: int = 30, encoder: str | None = None) -> None:
        draft = profile == RenderProfile.DRAFT
        self.width, self.height = (540, 960) if draft else (1080, 1920)
        self.fps = fps
        self.encoder = encoder if encoder in VIDEO_ENCODER_ARGS else (DRAFT_ENCODER if draft else SOFTWARE_ENCODER)

    def _fit(self, src: str, w: int, h: int, fit_mode: str = "cover", crop_x: int = 50, crop_y: int = 50, scale: int = 100) -> str:
        cx, cy = clamp_crop_x(crop_x), clamp_crop_x(crop_y)
        sc = clamp_int_range(scale, 100, 220, 100)
        sw, sh = max(w, int(round(w * sc / 100.0))), max(h, int(round(h * sc / 100.0)))
        if fit_mode == "contain":
            if sc <= 100:
                return f"{src}scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=#07090E,setsar=1,fps={self.fps}"
            return f"{src}scale={sw}:{sh}:force_original_aspect_ratio=decrease,pad=max(iw\\,{w}):max(ih\\,{h}):(ow-iw)/2:(oh-ih)/2:color=#07090E,crop={w}:{h}:(iw-ow)*{cx / 100:.2f}:(ih-oh)*{cy / 100:.2f},setsar=1,fps={self.fps}"
        if cx == 50 and cy == 50:
            crop_expr = f"crop={w}:{h}"
        elif cy == 50:
            crop_expr = f"crop={w}:{h}:(iw-ow)*{cx / 100:.2f}:(ih-oh)/2"
        else:
            crop_expr = f"crop={w}:{h}:(iw-ow)*{cx / 100:.2f}:(ih-oh)*{cy / 100:.2f}"
        return f"{src}scale={sw}:{sh}:force_original_aspect_ratio=increase,{crop_expr},setsar=1,fps={self.fps}"

    def _fit_contain(self, plan: _Plan, in_idx: int, w: int, h: int, crop_x: int = 50, crop_y: int = 50, scale: int = 100) -> str:
        cx, cy = clamp_crop_x(crop_x), clamp_crop_x(crop_y)
        sc = clamp_int_range(scale, 100, 220, 100)
        plan.filters.append(f"[{in_idx}:v]split=2[bg_{in_idx}][fg_{in_idx}]")
        plan.filters.append(
            f"[bg_{in_idx}]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=24:2,eq=brightness=-0.22[bgf_{in_idx}]"
        )
        if sc <= 100:
            plan.filters.append(f"[fg_{in_idx}]scale={w}:{h}:force_original_aspect_ratio=decrease[fgf_{in_idx}]")
        else:
            sw, sh = max(w, int(round(w * sc / 100.0))), max(h, int(round(h * sc / 100.0)))
            plan.filters.append(
                f"[fg_{in_idx}]scale={sw}:{sh}:force_original_aspect_ratio=decrease,crop=min(iw\\,{w}):min(ih\\,{h}):(iw-ow)*{cx / 100:.2f}:(ih-oh)*{cy / 100:.2f}[fgf_{in_idx}]"
            )
        return f"[bgf_{in_idx}][fgf_{in_idx}]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={self.fps}"

    def _fit_clip_src(self, plan: _Plan, path: str, length: float, w: int, h: int, slot: SlotClip) -> str:
        is_img = PurePath(path).suffix.lower() in IMAGE_SUFFIXES
        c_spd, has_c_spd = _speed_params(slot.clip_speed)
        in_len = round(length * c_spd, 3) if (not is_img and has_c_spd) else length
        in_idx = plan.add_input(path, in_len, self.fps, slot.media_offset_sec)
        if slot.fit_mode == "contain":
            base = self._fit_contain(plan, in_idx, w, h, slot.crop_x, slot.crop_y, slot.scale)
        else:
            base = self._fit(f"[{in_idx}:v]", w, h, slot.fit_mode, slot.crop_x, slot.crop_y, slot.scale)
        return f"{base},setpts=PTS/{c_spd:.3f},fps={self.fps},trim=duration={length:.3f},setpts=PTS-STARTPTS" if (not is_img and has_c_spd) else base

    def _motion(self, motion: str, w: int, h: int, is_img: bool = True) -> str:
        if motion in EQ_MAP:
            return "," + EQ_MAP[motion]
        if not is_img:
            return ""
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
        top = self._fit_clip_src(plan, path_a, length, w, half, slot) if path_a else self._black(w, half, length)
        bottom = self._fit_clip_src(plan, path_b, length, w, half, slot) if path_b else self._black(w, half, length)
        plan.filters += [f"{top}[{out}t]", f"{bottom}[{out}b]", f"[{out}t][{out}b]vstack=inputs=2,format=yuv420p[{out}]"]
        return out

    def _clip(self, plan: _Plan, slot: SlotClip, idx: int, length: float) -> str:
        """Bir slot için tam kare (WxH) klip üretir ve etiketini döner."""
        w, h, out = self.width, self.height, f"c{idx}"
        if slot.layout == "split_vertical":
            return self._split_clip(plan, slot, out, length)
        path_a = slot.media[0] if slot.media else ""
        is_img = bool(path_a) and PurePath(path_a).suffix.lower() in IMAGE_SUFFIXES
        base = self._fit_clip_src(plan, path_a, length, w, h, slot) if path_a else self._black(w, h, length)
        motion_fx = self._motion(slot.motion, w, h, is_img=is_img)
        if slot.layout == "center_overlay":
            card = "drawbox=x=iw*0.075:y=ih*0.4:w=iw*0.85:h=ih*0.2:color=black@0.8:t=fill,drawbox=x=iw*0.075:y=ih*0.4:w=iw*0.85:h=ih*0.2:color=white@0.25:t=3"
            plan.filters.append(f"{base},boxblur=20:2,eq=brightness=-0.25,{card}{motion_fx},format=yuv420p[{out}]")
        else:
            plan.filters.append(f"{base}{motion_fx},format=yuv420p[{out}]")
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

    def _add_template_audio(self, plan: _Plan, mix: AudioMixSpec, slots: list[SlotClip], fmt: str) -> str | None:
        if not mix.template_available:
            return None
        return add_broll_clip_audio(plan.inputs, plan.filters, slots, mix, fmt, has_audio_stream, IMAGE_SUFFIXES, _speed_params)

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

    def _mix_bed_and_voice(
        self, plan: _Plan, voice_idx: int, mix: AudioMixSpec, tpl_lbl: str | None, bgm_lbl: str | None, fmt: str, total_sec: float = 0.0
    ) -> str:
        beds = [lbl for lbl in (tpl_lbl, bgm_lbl) if lbl is not None]
        if not beds:
            voice_chain = f"[{voice_idx}:a]volume={mix.voice_volume:.2f},{fmt}"
            plan.filters.append(f"{voice_chain}[premix]")
            return "premix"
        apad_part = f",apad=whole_dur={total_sec:.3f}" if total_sec > 0.0 else ""
        voice_chain = f"[{voice_idx}:a]volume={mix.voice_volume:.2f},{fmt}{apad_part}"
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

        if tpl_lbl is None and bgm_lbl is None:
            if mix.voice_volume == 1.0 and not has_spd:
                return f"{voice_idx}:a"
            af = ([f"volume={mix.voice_volume:.2f}"] if mix.voice_volume != 1.0 else []) + ([f"atempo={spd:.2f}"] if has_spd else [])
            plan.filters.append(f"[{voice_idx}:a]{','.join(af)}[aout]")
            return "[aout]"

        base_mix = self._mix_bed_and_voice(plan, voice_idx, mix, tpl_lbl, bgm_lbl, fmt, total_sec)
        tempo_sfx = f",atempo={spd:.2f}" if has_spd else ""
        plan.filters.append(f"[{base_mix}]anull{tempo_sfx}[aout]" if has_spd else f"[{base_mix}]acopy[aout]")
        return "[aout]"

    def _apply_video_post(self, plan: _Plan, last: str, ass_path: str, mix: AudioMixSpec) -> None:
        spd, has_spd = _speed_params(mix.speed)
        v_spd = f",setpts=PTS/{spd:.3f}" if has_spd else ""
        x_pct = mix.mask_x_pct if mix.mask_x_pct is not None else (0 if mix.mask_mode == "box" else 10)
        w_pct = mix.mask_w_pct if mix.mask_w_pct is not None else (100 if mix.mask_mode == "box" else 80)
        y_pct = mix.mask_y_pct if mix.mask_y_pct is not None else mix.caption_y_pct
        h_pct = mix.mask_height_pct if mix.mask_height_pct is not None else 14
        steps, vid_in = build_caption_cleanup_steps(last, mix.mask_source_caption, mix.mask_mode, x_pct, y_pct, w_pct, h_pct, self.width, self.height)
        plan.filters.extend(steps)
        plan.filters.append(f"[{vid_in}]ass='{escape_ass_path(ass_path)}'{v_spd}[out_v]")

    def build(
        self, slots: list[SlotClip], audio_path: str, ass_path: str, output_path: str,
        total_sec: float, mode: Mode = "broll", base_video: str = "", mix: AudioMixSpec = AudioMixSpec(),
    ) -> list[str]:
        _ = (mode, base_video)
        if not slots:
            raise ValueError("En az bir slot gerekir.")
        plan = _Plan()
        last = self._broll(plan, slots)
        self._apply_video_post(plan, last, ass_path, mix)
        plan.inputs.extend(["-i", audio_path])
        audio_map = self._audio(plan, plan.input_count() - 1, mix, slots, total_sec)
        GraphValidator.validate_graph(plan.filters, ["[out_v]", audio_map])
        spd, has_spd = _speed_params(mix.speed)
        out_sec = total_sec / spd if has_spd else total_sec
        return [
            "ffmpeg", "-y", *plan.inputs, "-filter_complex", ";".join(plan.filters),
            "-map", "[out_v]", "-map", audio_map, *VIDEO_ENCODER_ARGS[self.encoder],
            "-c:a", "aac", "-b:a", "192k", "-t", f"{out_sec:.3f}", output_path,
        ]
