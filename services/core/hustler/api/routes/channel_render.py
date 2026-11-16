from __future__ import annotations

import asyncio
import contextlib
from dataclasses import asdict, dataclass
from pathlib import Path
import shutil
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
import structlog

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_media import build_template_cues
from services.core.hustler.api.routes.channel_schemas import (
    _VALID_LAYOUTS,
    TemplateTtsOnlyRequest,
    TemplateTtsRequest,
    get_channel_repo,
)
from services.core.hustler.api.routes.pipeline import (
    AudioRequest,
    _get_cpu_budget,
    _handle_render_cancellation,
    _resolve_subtitle_style,
    generate_audio,
)
from services.core.hustler.db import Database
from services.core.hustler.domain.models.profile import RenderProfile
from services.core.hustler.generators.subtitle_generator import (
    AssDocument,
    word_timings_from_slots,
)
from services.core.hustler.generators.timeline_compiler import (
    MIN_CLIP_SEC,
    AudioMixSpec,
    SlotClip,
    TimelineCompiler,
    has_audio_stream,
)
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.render.ffmpeg_runner import (
    FFmpegRunner,
    RenderFailed,
    RenderProgress,
    RenderStalled,
    RenderTimeout,
)
from services.core.hustler.storage.channels import ChannelRepository, ChannelTemplate
from services.core.hustler.storage.jobs import (
    TERMINAL_STATUSES,
    JobRepository,
    JobStateError,
    JobStatus,
)

logger = structlog.get_logger()
router = APIRouter(dependencies=[Depends(verify_token)])

_FFMPEG_LOG_TAIL_CHARS = 800


@router.post("/channels/{channel_id}/templates/{template_id}/tts")
async def synthesize_template_voice(
    channel_id: str, template_id: str, payload: TemplateTtsOnlyRequest, request: Request
) -> dict[str, object]:
    """Şablon metnini ElevenLabs ile seslendirir ve ses dosyasını şablona bağlar."""
    import services.core.hustler.api.routes.channels as ch_routes

    repo = get_channel_repo(request)
    tpl = await ch_routes._ensure_template(repo, channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Şablon bulunamadı")

    narration = (payload.narration_script or tpl.narration_script or tpl.title).strip()
    voice_id = (payload.voice_id or tpl.voice_id or "21m00Tcm4TlvDq8ikWAM").strip()
    audio_res = await generate_audio(
        AudioRequest(script_id=tpl.id, text=narration, voice_id=voice_id, subtitle_style=payload.subtitle_style),
        request,
    )
    audio_path = str(audio_res.get("audio_path") or f"cache_audio/{tpl.id}.wav")
    ass_path = str(audio_res.get("ass_path") or f"cache_audio/{tpl.id}.ass")
    dur = float(str(audio_res.get("duration_seconds") or tpl.duration_sec))
    cues = build_template_cues(narration, dur)
    updated = await repo.update_template(
        channel_id, template_id, narration_script=narration, subtitle_cues=cues,
        voice_id=voice_id, audio_path=audio_path, ass_path=ass_path,
    )
    return {"template": (updated or tpl).to_dict(), "audio_path": audio_path, "ass_path": ass_path, "duration_seconds": dur}


def _template_slot_clips(slots: list[dict[str, object]], fallback_sec: float) -> list[SlotClip]:
    clips = [
        SlotClip(
            start_sec=float(str(s.get("start_sec", 0.0))),
            end_sec=float(str(s.get("end_sec", fallback_sec))),
            layout=str(s.get("layout")) if s.get("layout") in _VALID_LAYOUTS else "fullscreen",
            transition=str(s.get("transition") or "crossfade"),
            motion=str(s.get("motionEffect") or "none"),
            keep_template_audio=s.get("keepTemplateAudio") is not False,
            fit_mode="contain" if s.get("fitMode") == "contain" else "cover",
            media=(str(s.get("media_path") or ""),) if str(s.get("media_path") or "") else (),
            media_b=str(s.get("media_path_b") or ""),
            sfx=str(s.get("sfx") or "none"),
            sfx_volume=float(str(s.get("sfxVolume", 0.8))),
            media_offset_sec=max(0.0, float(str(s.get("mediaOffsetSec", 0.0)))),
        )
        for s in slots
    ]
    return clips or [SlotClip(0.0, max(fallback_sec, MIN_CLIP_SEC))]


async def _run_render_ffmpeg(cmd: list[str], required_inputs: list[str], output_path: str) -> None:
    if not shutil.which("ffmpeg"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FFmpeg bulunamadı. Render için FFmpeg kurulu ve PATH üzerinde olmalıdır.",
        )
    missing = [Path(p).name for p in required_inputs if not Path(p).is_file()]
    if missing:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Render için eksik medya dosyası: {', '.join(missing)}")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    _, stderr = await proc.communicate()
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size <= 0:
        logger.warning("template_render_failed", returncode=proc.returncode, stderr_tail=stderr.decode("utf-8", errors="replace")[-_FFMPEG_LOG_TAIL_CHARS:])
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"FFmpeg render başarısız oldu (çıkış kodu {proc.returncode}). Ayrıntılar günlükte.")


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
    mode: Literal["blueprint", "broll"]
    base_video: str
    mix: AudioMixSpec
    required_inputs: list[str]
    out_rel: str


def _validate_render_inputs(
    tpl: ChannelTemplate, clips: list[SlotClip], audio_path: str, mode: Literal["blueprint", "broll"], bgm_path: str = ""
) -> tuple[bool, list[str]]:
    slot_files = [p for c in clips for p in (*c.media, *((c.media_b,) if c.media_b else ())) if p]
    use_base = bool(tpl.base_video_path) and mode == "blueprint"
    if not slot_files and not use_base:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Render için en az bir sahne medyası gerekir (B-Roll modunda referans video kullanılmaz).")
    required = [audio_path, *slot_files, *([tpl.base_video_path] if use_base else []), *([bgm_path] if bgm_path else [])]
    missing = [Path(p).name for p in required if not Path(p).is_file()]
    if missing:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Render için eksik medya dosyası: {', '.join(missing)}")
    return use_base, required


def _sync_slot_subtitles_to_ass(slots: list[dict[str, object]], ass_path: str, dur: float, payload: TemplateTtsRequest) -> None:
    timings = word_timings_from_slots(slots, dur)
    if not timings:
        return
    ass_file = Path(ass_path)
    ass_file.parent.mkdir(parents=True, exist_ok=True)
    ass_file.write_text(AssDocument.generate(timings, _resolve_subtitle_style(payload.subtitle_style)), encoding="utf-8")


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
    audio_res = await generate_audio(AudioRequest(script_id=tpl.id, text=narration, voice_id=voice_id, subtitle_style=payload.subtitle_style), request)
    audio_path = str(audio_res.get("audio_path") or f"cache_audio/{tpl.id}.wav")
    ass_path = str(audio_res.get("ass_path") or f"cache_audio/{tpl.id}.ass")
    dur = float(str(audio_res.get("duration_seconds") or tpl.duration_sec))
    _sync_slot_subtitles_to_ass(tpl.slots, ass_path, dur, payload)
    cues = build_template_cues(narration, dur)
    clips = _template_slot_clips(tpl.slots, dur)
    bgm_path = payload.bgm_path.strip() or tpl.bgm_path
    use_base, required = _validate_render_inputs(tpl, clips, audio_path, payload.mode, bgm_path)
    prof = RenderProfile.FINAL if payload.profile.upper() == "FINAL" else RenderProfile.DRAFT
    encoder = await ch_routes._resolve_active_encoder(payload.profile, request)
    template_audio = use_base and payload.original_audio and payload.template_volume > 0 and await asyncio.to_thread(has_audio_stream, tpl.base_video_path)
    mask_caption = bool(payload.mask_source_caption or (payload.subtitle_style and payload.subtitle_style.mask_source_caption))
    mix = AudioMixSpec(
        template_volume=payload.template_volume / 100,
        voice_volume=payload.voice_volume / 100,
        duck=payload.auto_ducking,
        template_available=template_audio,
        speed=payload.speed,
        bgm_path=bgm_path,
        bgm_volume=payload.bgm_volume / 100,
        sfx_volume=payload.sfx_volume / 100,
        duck_level=payload.duck_level,
        suppress_vocals=payload.suppress_vocals,
        bgm_offset_sec=payload.bgm_offset_sec,
        bgm_fade_in=payload.bgm_fade_in,
        bgm_fade_out=payload.bgm_fade_out,
        mask_source_caption=mask_caption,
        caption_y_pct=payload.subtitle_style.yPct if payload.subtitle_style else 78,
    )
    prep = _PreparedTemplateRender(
        channel_id=channel_id, template_id=template_id, narration=narration, voice_id=voice_id, audio_path=audio_path, ass_path=ass_path,
        dur=dur, cues=cues, clips=clips, prof=prof, encoder=encoder, total_sec=max(c.end_sec for c in clips),
        mode=payload.mode, base_video=tpl.base_video_path if use_base else "", mix=mix, required_inputs=required, out_rel=f"renders/{tpl.id}_reels.mp4",
    )
    return repo, tpl, prep


def _build_template_cmd(prep: _PreparedTemplateRender, encoder_override: str | None = None) -> list[str]:
    compiler = TimelineCompiler(prep.prof) if (prep.prof == RenderProfile.DRAFT and encoder_override is None) else TimelineCompiler(prep.prof, encoder=encoder_override or prep.encoder)
    return compiler.build(prep.clips, audio_path=prep.audio_path, ass_path=prep.ass_path, output_path=prep.out_rel, total_sec=prep.total_sec, mode=prep.mode, base_video=prep.base_video, mix=prep.mix)


async def _ensure_job_repo(request: Request) -> JobRepository:
    existing = getattr(request.app.state, "job_repo", None)
    if isinstance(existing, JobRepository):
        return existing
    db = getattr(request.app.state, "db", None)
    if not isinstance(db, Database):
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Veritabanı başlatılmamış (DB not initialized in app.state)")
    job_repo = JobRepository(db)
    await job_repo.init_table()
    request.app.state.job_repo = job_repo
    return job_repo


async def _emit_template_job_progress(
    job_id: str, prep: _PreparedTemplateRender, profile_label: str, pct: int, job_repo: JobRepository, broker: EventBroker | None
) -> None:
    step = f"Kareler işleniyor: %{pct}"
    with contextlib.suppress(JobStateError):
        await job_repo.update(job_id, JobStatus.RENDERING, progress_pct=pct, current_step=step)
    if broker:
        broker.broadcast("job_progress", {"job_id": job_id, "channel_id": prep.channel_id, "template_id": prep.template_id, "profile": profile_label, "status": "RENDERING", "progress": pct, "step": step})


async def _run_template_ffmpeg_once(
    cmd: list[str], prep: _PreparedTemplateRender, profile_label: str, job_id: str, cpu_budget: asyncio.Semaphore, job_repo: JobRepository, broker: EventBroker | None
) -> None:
    runner = FFmpegRunner(cpu_budget=cpu_budget, target_duration_sec=prep.total_sec)
    async for evt in runner.run(cmd, prep.out_rel):
        if isinstance(evt, RenderProgress):
            await _emit_template_job_progress(job_id, prep, profile_label, min(99, max(6, int(round(evt.progress)))), job_repo, broker)


async def _run_template_ffmpeg_with_fallback(
    prep: _PreparedTemplateRender, profile_label: str, job_id: str, cpu_budget: asyncio.Semaphore, job_repo: JobRepository, broker: EventBroker | None
) -> None:
    Path(prep.out_rel).parent.mkdir(parents=True, exist_ok=True)
    try:
        await _run_template_ffmpeg_once(_build_template_cmd(prep), prep, profile_label, job_id, cpu_budget, job_repo, broker)
    except RenderFailed as err:
        if isinstance(err, (RenderTimeout, RenderStalled)) or prep.prof != RenderProfile.FINAL or prep.encoder == "libx264":
            raise
        logger.warning("template_job_gpu_fallback", failed_encoder=prep.encoder, error=str(err))
        await _run_template_ffmpeg_once(_build_template_cmd(prep, encoder_override="libx264"), prep, profile_label, job_id, cpu_budget, job_repo, broker)


async def _mark_template_job_failed(job_id: str, prep: _PreparedTemplateRender, exc: Exception, job_repo: JobRepository, broker: EventBroker | None) -> None:
    current = await job_repo.get(job_id)
    if current is not None and current.status in TERMINAL_STATUSES:
        return
    msg = str(exc)[:300]
    with contextlib.suppress(JobStateError):
        await job_repo.update(job_id, JobStatus.FAILED, current_step="Hata", error_message=msg)
    if broker:
        broker.broadcast("job_failed", {"job_id": job_id, "channel_id": prep.channel_id, "template_id": prep.template_id, "status": "FAILED", "error": msg})


async def _run_template_render_job(
    job_id: str, prep: _PreparedTemplateRender, profile_label: str, repo: ChannelRepository, job_repo: JobRepository, broker: EventBroker | None, cpu_budget: asyncio.Semaphore, running_jobs: object = None
) -> None:
    try:
        await _run_template_ffmpeg_with_fallback(prep, profile_label, job_id, cpu_budget, job_repo, broker)
        await repo.update_template(prep.channel_id, prep.template_id, rendered_output_path=prep.out_rel)
        await job_repo.update(job_id, JobStatus.COMPLETED, progress_pct=100, current_step="Tamamlandı", output_path=prep.out_rel)
        if broker:
            broker.broadcast("job_completed", {"job_id": job_id, "channel_id": prep.channel_id, "template_id": prep.template_id, "status": "COMPLETED", "output_path": prep.out_rel, "audio_path": prep.audio_path})
    except asyncio.CancelledError:
        await _handle_render_cancellation(job_id, job_repo, broker)
        raise
    except Exception as exc:
        await _mark_template_job_failed(job_id, prep, exc, job_repo, broker)
    finally:
        if isinstance(running_jobs, dict):
            running_jobs.pop(job_id, None)


def _render_studio_persist_args(
    payload: TemplateTtsRequest,
) -> tuple[str, dict[str, int | float | bool], Optional[dict[str, object]], bool, bool, str]:
    return (
        payload.mode,
        {
            "template": int(payload.template_volume),
            "voice": int(payload.voice_volume),
            "speed": float(payload.speed),
            "bgm": int(payload.bgm_volume),
            "sfx": int(payload.sfx_volume),
            "duck_level": float(payload.duck_level),
            "suppress_vocals": bool(payload.suppress_vocals),
            "bgm_offset_sec": float(payload.bgm_offset_sec),
            "bgm_fade_in": float(payload.bgm_fade_in),
            "bgm_fade_out": float(payload.bgm_fade_out),
        },
        asdict(payload.subtitle_style) if payload.subtitle_style is not None else None,
        payload.original_audio,
        payload.auto_ducking,
        payload.bgm_path.strip(),
    )


@router.post("/channels/{channel_id}/templates/{template_id}/render")
async def synthesize_and_render_template(channel_id: str, template_id: str, payload: TemplateTtsRequest, request: Request) -> dict[str, object]:
    repo, tpl, prep = await _prepare_template_render(channel_id, template_id, payload, request)
    cmd = _build_template_cmd(prep)
    try:
        await _run_render_ffmpeg(cmd, prep.required_inputs, prep.out_rel)
    except HTTPException as exc:
        can_fallback = exc.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR and prep.prof == RenderProfile.FINAL and prep.encoder != "libx264"
        if not can_fallback:
            raise
        logger.warning("template_gpu_encoder_fallback", failed_encoder=prep.encoder)
        cmd = _build_template_cmd(prep, encoder_override="libx264")
        await _run_render_ffmpeg(cmd, prep.required_inputs, prep.out_rel)

    st_mode, st_mix, st_sub, st_orig, st_duck, st_bgm = _render_studio_persist_args(payload)
    updated = await repo.update_template(
        channel_id, template_id, duration_sec=prep.dur, narration_script=prep.narration, subtitle_cues=prep.cues,
        voice_id=prep.voice_id, audio_path=prep.audio_path, ass_path=prep.ass_path, rendered_output_path=prep.out_rel,
        mode=st_mode, audio_mix=st_mix, subtitle_style=st_sub, has_original_audio=st_orig, auto_ducking=st_duck,
        bgm_path=st_bgm or None,
    )
    return {"template": (updated or tpl).to_dict(), "audio_path": prep.audio_path, "ass_path": prep.ass_path, "rendered_output_path": prep.out_rel, "duration_seconds": prep.dur, "ffmpeg_args_count": len(cmd)}


@router.post("/channels/{channel_id}/templates/{template_id}/render-job", status_code=status.HTTP_202_ACCEPTED)
async def start_template_render_job(channel_id: str, template_id: str, payload: TemplateTtsRequest, request: Request) -> dict[str, object]:
    repo, _tpl, prep = await _prepare_template_render(channel_id, template_id, payload, request)
    st_mode, st_mix, st_sub, st_orig, st_duck, st_bgm = _render_studio_persist_args(payload)
    await repo.update_template(
        channel_id, template_id, duration_sec=prep.dur, narration_script=prep.narration, subtitle_cues=prep.cues,
        voice_id=prep.voice_id, audio_path=prep.audio_path, ass_path=prep.ass_path,
        mode=st_mode, audio_mix=st_mix, subtitle_style=st_sub, has_original_audio=st_orig, auto_ducking=st_duck,
        bgm_path=st_bgm or None,
    )
    job_repo = await _ensure_job_repo(request)
    job_id = await job_repo.create()
    step = f"Render başlatıldı ({prep.encoder})"
    await job_repo.update(job_id, JobStatus.RENDERING, progress_pct=5, current_step=step)

    broker_obj = getattr(request.app.state, "event_broker", None)
    broker = broker_obj if isinstance(broker_obj, EventBroker) else None
    if broker:
        broker.broadcast("job_progress", {"job_id": job_id, "channel_id": channel_id, "template_id": template_id, "profile": payload.profile, "status": "RENDERING", "progress": 5, "step": step})

    running_jobs = getattr(request.app.state, "running_jobs", None)
    if not isinstance(running_jobs, dict):
        running_jobs = {}
        request.app.state.running_jobs = running_jobs

    task = asyncio.create_task(_run_template_render_job(job_id, prep, payload.profile, repo, job_repo, broker, _get_cpu_budget(request), running_jobs))
    running_jobs[job_id] = task
    return {"job_id": job_id, "status": "RENDERING", "progress": 5, "encoder": prep.encoder, "audio_path": prep.audio_path, "ass_path": prep.ass_path, "output_path": prep.out_rel}
