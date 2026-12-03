from __future__ import annotations

import contextlib
from dataclasses import dataclass
from pathlib import Path
import shutil
import time
from typing import Literal, Optional

from fastapi import HTTPException, Request, status

from services.core.hustler.api.routes.channel_media import build_template_cues
from services.core.hustler.api.routes.channel_schemas import _VALID_LAYOUTS, TemplateTtsRequest, get_channel_repo
from services.core.hustler.api.routes.pipeline import AudioRequest, _resolve_subtitle_style, generate_audio
from services.core.hustler.domain.models.profile import RenderProfile
from services.core.hustler.generators.subtitle_generator import AssDocument, word_timings_from_slots
from services.core.hustler.generators.timeline_compiler import MIN_CLIP_SEC, AudioMixSpec, SlotClip, slot_clip_from_dict
from services.core.hustler.infrastructure.elevenlabs_voices import voice_settings_cache_suffix
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
from services.core.hustler.services.voice_mastering import probe_audio_duration_sec
from services.core.hustler.storage.channels import ChannelRepository, ChannelTemplate

_DEFAULT_GEN_AUDIO = generate_audio


@dataclass(frozen=True)
class _PreparedTemplateRender:
    channel_id: str
    template_id: str
    narration: str
    voice_id: str
    audio_path: str
    ass_path: str
    dur: float
    cues: list[dict[str, object]]
    clips: list[SlotClip]
    prof: RenderProfile
    encoder: str
    total_sec: float
    mode: Literal["broll"]
    base_video: str
    mix: AudioMixSpec
    required_inputs: list[str]
    out_rel: str


def _parse_word_timings(raw: object) -> list[WordTiming]:
    if not isinstance(raw, list):
        return []
    out: list[WordTiming] = []
    for item in raw:
        if isinstance(item, dict) and str(item.get("word") or "").strip():
            out.append(WordTiming(word=str(item["word"]), start_ms=int(str(item.get("start_ms", 0))), end_ms=int(str(item.get("end_ms", 0)))))
    return out


def _template_slot_clips(slots: list[dict[str, object]], fallback_sec: float) -> list[SlotClip]:
    clips = [slot_clip_from_dict(s, fallback_sec, _VALID_LAYOUTS) for s in slots]
    return clips or [SlotClip(0.0, max(fallback_sec, MIN_CLIP_SEC))]


def _validate_render_inputs(clips: list[SlotClip], audio_path: str, bgm_path: str = "") -> list[str]:
    slot_files = [p for c in clips for p in (*c.media, *((c.media_b,) if c.media_b else ())) if p]
    if not slot_files:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Render için en az bir sahne medyası gerekir (B-Roll modunda referans video kullanılmaz).")
    required = [audio_path, *slot_files, *([bgm_path] if bgm_path else [])]
    missing = [Path(p).name for p in required if not Path(p).is_file()]
    if missing:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Render için eksik medya dosyası: {', '.join(missing)}")
    return required


def _next_reels_output_path(tpl_id: str) -> str:
    renders_dir = Path("renders")
    if renders_dir.is_dir():
        for old_file in renders_dir.glob(f"{tpl_id}*_reels.mp4"):
            with contextlib.suppress(OSError):
                old_file.unlink()
    return f"renders/{tpl_id}_{int(time.time() * 1000)}_reels.mp4"


def _word_ms_bounds(words: list[str], cs: float, ce: float) -> list[WordTiming]:
    if not words:
        return []
    s_ms, e_ms = max(0, int(round(cs * 1000))), max(60 * len(words), int(round(ce * 1000)))
    step = max(60, (e_ms - s_ms) // len(words))
    return [
        WordTiming(
            word=w,
            start_ms=(ws := min(max(0, e_ms - 60), s_ms + i * step)),
            end_ms=e_ms if i == len(words) - 1 else max(ws + 60, min(e_ms, s_ms + (i + 1) * step)),
        )
        for i, w in enumerate(words)
    ]


def _parse_cue_words(cue: dict[str, object], cs: float, ce: float, cue_text: str) -> list[WordTiming]:
    raw_words = cue.get("words")
    parsed: list[tuple[str, float, float]] = []
    if isinstance(raw_words, list):
        for item in raw_words:
            if isinstance(item, dict) and str(item.get("w") or "").strip():
                ws, we = float(str(item.get("s", cs))), float(str(item.get("e", ce)))
                parsed.append((str(item["w"]).strip(), ws, max(ws + 0.04, we)))
    if not parsed or (cue_text and " ".join(w for w, _, _ in parsed) != cue_text):
        return _word_ms_bounds(cue_text.split(), cs, ce)
    orig_s, orig_e = parsed[0][1], max(parsed[-1][2], parsed[0][1] + 0.05)
    same_span = abs(orig_s - cs) <= 0.05 and abs(orig_e - ce) <= 0.05
    scale = 1.0 if same_span else (ce - cs) / max(0.05, orig_e - orig_s)
    out: list[WordTiming] = []
    for w, ws, we in parsed:
        ms_s = max(0, int(round((ws if same_span else cs + (ws - orig_s) * scale) * 1000)))
        ms_e = max(ms_s + 40, int(round((we if same_span else cs + (we - orig_s) * scale) * 1000)))
        out.append(WordTiming(word=w, start_ms=ms_s, end_ms=ms_e))
    return out


def _word_timings_from_cues(cues: list[dict[str, object]], default_dur: float) -> list[WordTiming]:
    timings: list[WordTiming] = []
    for cue in cues:
        cs = max(0.0, float(str(cue.get("start_sec", 0.0))))
        ce = max(cs + 0.1, float(str(cue.get("end_sec", default_dur))))
        timings.extend(_parse_cue_words(cue, cs, ce, str(cue.get("text") or "").strip()))
    return timings


def _sync_slot_subtitles_to_ass(
    slots: list[dict[str, object]], ass_path: str, dur: float, payload: TemplateTtsRequest,
    has_real_alignment: bool = False, word_timings: Optional[list[WordTiming]] = None,
    cues: Optional[list[dict[str, object]]] = None,
) -> None:
    if has_real_alignment and not word_timings and not cues:
        return
    cue_timings = _word_timings_from_cues(cues, dur) if cues else []
    timings = cue_timings or (word_timings if word_timings else word_timings_from_slots(slots, dur))
    if not timings:
        return
    ass_file = Path(ass_path)
    ass_file.parent.mkdir(parents=True, exist_ok=True)
    ass_file.write_text(AssDocument.generate(timings, _resolve_subtitle_style(payload.subtitle_style)), encoding="utf-8")


async def _resolve_render_audio(
    tpl: ChannelTemplate, narration: str, voice_id: str, payload: TemplateTtsRequest, request: Request
) -> tuple[str, str, float, bool, list[WordTiming], list[dict[str, object]]]:
    saved_txt, saved_vid = (tpl.narration_script or "").strip(), (tpl.voice_id or "").strip()
    req_vs = voice_settings_cache_suffix(payload.voice_settings)
    saved_vs = voice_settings_cache_suffix((tpl.template_dna or {}).get("voice_settings"))
    if (
        tpl.audio_path
        and Path(tpl.audio_path).is_file()
        and narration == saved_txt
        and voice_id == saved_vid
        and req_vs == saved_vs
    ):
        probed = probe_audio_duration_sec(Path(tpl.audio_path))
        dur = probed if probed > 0.05 else tpl.duration_sec
        existing_cues = [dict(c) for c in tpl.subtitle_cues if isinstance(c, dict)] if tpl.subtitle_cues else []
        return tpl.audio_path, tpl.ass_path or f"cache_audio/{tpl.id}.ass", dur, False, [], existing_cues

    from services.core.hustler.api.routes import channel_render as cr_routes

    gen_fn = cr_routes.generate_audio if cr_routes.generate_audio is not _DEFAULT_GEN_AUDIO else generate_audio
    res = await gen_fn(
        AudioRequest(
            script_id=tpl.id, text=narration, voice_id=voice_id,
            subtitle_style=payload.subtitle_style, voice_settings=payload.voice_settings,
        ),
        request,
    )
    audio_path = str(res.get("audio_path") or f"cache_audio/{tpl.id}.wav")
    ass_path = str(res.get("ass_path") or f"cache_audio/{tpl.id}.ass")
    dur = float(str(res.get("duration_seconds") or tpl.duration_sec))
    raw_cues = res.get("subtitle_cues")
    cues = [dict(c) for c in raw_cues if isinstance(c, dict)] if isinstance(raw_cues, list) and raw_cues else (
        [dict(c) for c in tpl.subtitle_cues if isinstance(c, dict)] if tpl.subtitle_cues else []
    )
    return audio_path, ass_path, dur, bool(res.get("has_real_alignment")), _parse_word_timings(res.get("word_timings")), cues


def _build_mix_spec(payload: TemplateTtsRequest, template_audio: bool, bgm_path: str) -> AudioMixSpec:
    sub = payload.subtitle_style
    return AudioMixSpec(
        template_volume=payload.template_volume / 100, voice_volume=payload.voice_volume / 100,
        duck=payload.auto_ducking, template_available=template_audio, speed=payload.speed,
        bgm_path=bgm_path, bgm_volume=payload.bgm_volume / 100, sfx_volume=payload.sfx_volume / 100,
        duck_level=payload.duck_level, suppress_vocals=payload.suppress_vocals,
        bgm_offset_sec=payload.bgm_offset_sec, bgm_fade_in=payload.bgm_fade_in, bgm_fade_out=payload.bgm_fade_out,
        mask_source_caption=bool(payload.mask_source_caption or (sub and sub.mask_source_caption)),
        mask_mode=sub.mask_mode if sub else "delogo", caption_y_pct=sub.yPct if sub else 78,
        mask_x_pct=sub.mask_x_pct if sub else None, mask_w_pct=sub.mask_w_pct if sub else None,
        mask_y_pct=sub.mask_y_pct if sub else None, mask_height_pct=sub.mask_height_pct if sub else None,
    )


async def _prepare_template_render(
    channel_id: str, template_id: str, payload: TemplateTtsRequest, request: Request
) -> tuple[ChannelRepository, ChannelTemplate, _PreparedTemplateRender]:
    import services.core.hustler.api.routes.channels as ch_routes

    repo = get_channel_repo(request)
    tpl = await ch_routes._ensure_template(repo, channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Şablon bulunamadı")
    if not shutil.which("ffmpeg"):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="FFmpeg bulunamadı. Render için FFmpeg kurulu ve PATH üzerinde olmalıdır.")

    narration = (payload.narration_script or tpl.narration_script or tpl.title).strip()
    voice_id = (payload.voice_id or tpl.voice_id or "21m00Tcm4TlvDq8ikWAM").strip()
    audio_path, ass_path, dur, has_real, wt, explicit_cues = await _resolve_render_audio(tpl, narration, voice_id, payload, request)
    clips = _template_slot_clips(tpl.slots, max(tpl.duration_sec, dur))
    total_sec = max(c.end_sec for c in clips)
    _sync_slot_subtitles_to_ass(tpl.slots, ass_path, total_sec, payload, has_real_alignment=has_real, word_timings=wt, cues=explicit_cues)
    cues = explicit_cues or build_template_cues(narration, total_sec)
    bgm_path = payload.bgm_path.strip() or tpl.bgm_path
    required = _validate_render_inputs(clips, audio_path, bgm_path)
    prof = RenderProfile.FINAL if payload.profile.upper() == "FINAL" else RenderProfile.DRAFT
    encoder = await ch_routes._resolve_active_encoder(payload.profile, request)
    has_broll = any(c.media and c.keep_template_audio and c.clip_volume > 0 for c in clips)
    template_audio = payload.original_audio and payload.template_volume > 0 and has_broll
    prep = _PreparedTemplateRender(
        channel_id=channel_id, template_id=template_id, narration=narration, voice_id=voice_id, audio_path=audio_path,
        ass_path=ass_path, dur=total_sec, cues=cues, clips=clips, prof=prof, encoder=encoder, total_sec=total_sec,
        mode="broll", base_video="",
        mix=_build_mix_spec(payload, template_audio, bgm_path), required_inputs=required, out_rel=_next_reels_output_path(tpl.id),
    )
    return repo, tpl, prep
