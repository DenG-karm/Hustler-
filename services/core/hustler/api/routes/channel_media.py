from __future__ import annotations

import base64
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_schemas import (
    ELEVENLABS_VOICES,
    MediaUploadRequest,
    TemplateCreateRequest,
    TemplateFromUrlRequest,
    TemplateUpdateRequest,
    get_channel_repo,
)
from services.core.hustler.generators.sfx_synthesizer import SFX_SPECS, ensure_sfx_pack
from services.core.hustler.infrastructure.youtube_downloader import YouTubeDownloader
from services.core.hustler.providers.transcript import TranscriptProvider
from services.core.hustler.services.channel_profile import (
    ChannelProfile,
    build_channel_nle_presets,
    build_channel_profile,
)
from services.core.hustler.storage.channels import Channel, ChannelRepository, ChannelTemplate
import structlog

logger = structlog.get_logger()
router = APIRouter(dependencies=[Depends(verify_token)])

_ALLOWED_MEDIA_EXTS: set[str] = {
    ".mp4", ".mov", ".webm", ".mkv", ".avi",
    ".mp3", ".wav", ".m4a",
    ".png", ".jpg", ".jpeg", ".webp",
}


async def get_or_build_channel_profile(
    repo: ChannelRepository,
    channel: Channel,
    request: Request,
    force_refresh: bool = False,
) -> ChannelProfile:
    import services.core.hustler.api.routes.channels as ch_routes

    if not force_refresh and channel.profile_json:
        try:
            data = json.loads(channel.profile_json)
            if isinstance(data, dict):
                return ChannelProfile.from_dict(data)
        except Exception:
            pass

    live_stats: Optional[dict[str, object]] = None
    try:
        live_stats = await ch_routes.fetch_channel_live_stats(channel.channel_url)
    except Exception as e:
        logger.warning("live_stats_fetch_failed_for_profile", error=str(e), channel_id=channel.id)

    llm = ch_routes._resolve_chat_llm(request)
    profile = await build_channel_profile(channel, live_stats=live_stats, llm=llm)
    await repo.save_profile(channel.id, json.dumps(profile.to_dict(), ensure_ascii=False))
    return profile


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
        "directive": f"9:16 dikey kurgu ({seg}s), {transition} geçişi ve {motion} kamera hareketi.",
        "prompt": "Cinematic vertical 9:16 shot, dramatic volumetric lighting, 8k photorealistic --ar 9:16 --v 6.0",
        "subtitle": "",
    }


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


def _validate_media_upload(filename: str, source_path: str) -> Path | None:
    fn = filename.strip()
    if fn and Path(fn).suffix.lower() not in _ALLOWED_MEDIA_EXTS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Desteklenmeyen dosya uzantısı")
    raw = source_path.strip()
    if not raw:
        return None
    p = Path(raw)
    if ".." in p.parts or p.is_symlink() or not p.is_file() or p.suffix.lower() not in _ALLOWED_MEDIA_EXTS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Geçersiz veya güvensiz kaynak dosya yolu")
    return p


@router.post("/channels/{channel_id}/media-upload")
async def upload_channel_media(channel_id: str, payload: MediaUploadRequest, request: Request) -> dict[str, object]:
    _ = get_channel_repo(request)
    src = _validate_media_upload(payload.filename, payload.source_path)
    safe_ch = re.sub(r"[^a-zA-Z0-9._-]", "_", channel_id) or "default"
    media_dir = Path("assets/channel_media") / safe_ch
    media_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(payload.filename or "media.mp4").name) or "media.mp4"
    dest = media_dir / safe_name
    if src is not None:
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
    elif payload.content_base64.strip():
        decoded = base64.b64decode(payload.content_base64.strip().split(",")[-1])
        if not decoded:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Geçerli bir medya dosyası yüklenmedi.")
        dest.write_bytes(decoded)
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Geçerli bir medya dosyası yüklenmedi.")
    dur, has_audio = _probe_media_meta(dest, 15.0)
    return {"stored_path": dest.as_posix(), "duration_sec": dur, "has_original_audio": has_audio}


def _extract_yt_video_id(url: str) -> str:
    for pat in (r"shorts/([a-zA-Z0-9_-]{6,})", r"v=([a-zA-Z0-9_-]{6,})", r"youtu\.be/([a-zA-Z0-9_-]{6,})"):
        m = re.search(pat, url)
        if m:
            return m.group(1)
    clean = re.sub(r"[^a-zA-Z0-9_-]", "", Path(url).stem)
    return clean[:16] if len(clean) >= 6 else "shorts_clone"


async def _download_template_video(channel_id: str, url: str) -> str:
    safe_ch = re.sub(r"[^a-zA-Z0-9._-]", "_", channel_id) or "default"
    dl_dir = Path("assets/channel_media") / safe_ch
    dl_dir.mkdir(parents=True, exist_ok=True)
    try:
        path_str = await YouTubeDownloader(download_dir=dl_dir.as_posix(), timeout_sec=45.0).download(url, kind="video")
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Kaynak video indirilemedi.") from exc
    if not path_str or not Path(path_str).is_file() or Path(path_str).stat().st_size <= 0:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Kaynak video indirilemedi.")
    return Path(path_str).as_posix()


async def _fetch_yt_transcript(video_id: str) -> str:
    try:
        res = await TranscriptProvider(target_language="tr").get_transcript(video_id)
        if res.text and res.text.strip():
            return res.text.strip()
    except Exception:
        pass
    return ""


def _apply_transcript_to_slots(
    slots: list[dict[str, object]], transcript: str, dur: float
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    words = transcript.split()
    total = max(1, len(slots))
    chunk_sz = max(1, (len(words) + total - 1) // total)
    cues: list[dict[str, object]] = []
    for i, s in enumerate(slots):
        part = " ".join(words[i * chunk_sz : (i + 1) * chunk_sz]).strip() or (words[-1] if words else "")
        s["subtitle"] = part
        cues.append({
            "index": i + 1,
            "start_sec": float(str(s.get("start_sec", 0.0))),
            "end_sec": float(str(s.get("end_sec", round(dur, 1)))),
            "text": part,
        })
    return slots, cues


@router.post("/channels/{channel_id}/templates/from-url", status_code=status.HTTP_201_CREATED)
async def create_template_from_url(channel_id: str, payload: TemplateFromUrlRequest, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    if await repo.get_by_id(channel_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    video_id = _extract_yt_video_id(payload.url.strip())
    video_path = await _download_template_video(channel_id, payload.url.strip())
    detected_dur, slots, has_orig_audio = deconstruct_template_video(video_path, payload.duration_sec)
    narration = await _fetch_yt_transcript(video_id)
    cues: list[dict[str, object]] = []
    if narration:
        slots, cues = _apply_transcript_to_slots(slots, narration, detected_dur)
    title = payload.title.strip() or f"Shorts Klon #{video_id[:8]}"
    tpl = await repo.create_template(
        channel_id=channel_id, title=title, base_video_path=video_path, duration_sec=detected_dur,
        slots=slots, narration_script=narration, has_original_audio=has_orig_audio,
    )
    if cues:
        tpl = await repo.update_template(channel_id, tpl.id, subtitle_cues=cues) or tpl
    return {"template": tpl.to_dict(), "extracted_cuts": len(slots), "transcript_found": bool(narration)}


async def get_sfx_pack(request: Request) -> dict[str, object]:
    """Dahili telifsiz geçiş SFX paketini garanti eder ve yerel dosya yollarını döndürür."""
    _ = get_channel_repo(request)
    pack = ensure_sfx_pack()
    return {
        "sfx": [
            {"id": sfx_id, "label": label, "duration_sec": dur, "path": pack[sfx_id].as_posix()}
            for sfx_id, label, dur in SFX_SPECS
        ]
    }


@router.get("/channels/{channel_id}/templates")
async def list_channel_templates(channel_id: str, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    profile = await get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    templates = await repo.list_templates(channel_id)
    return {
        "channel_id": channel_id,
        "templates": [t.to_dict() for t in templates],
        "presets": build_channel_nle_presets(profile),
        "voices": ELEVENLABS_VOICES,
        "elevenlabs_configured": bool(os.environ.get("ELEVENLABS_API_KEY")),
    }


@router.get("/channels/{channel_id}/templates/{template_id}")
async def get_channel_template(channel_id: str, template_id: str, request: Request) -> dict[str, object]:
    """Tek bir kanal şablonunu SQLite veritabanından okur."""
    tpl = await get_channel_repo(request).get_template(channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Şablon bulunamadı")
    return {"template": tpl.to_dict()}


@router.post("/channels/{channel_id}/templates", status_code=status.HTTP_201_CREATED)
async def create_channel_template(channel_id: str, payload: TemplateCreateRequest, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    if await repo.get_by_id(channel_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    detected_dur, detected_slots, has_orig_audio = deconstruct_template_video(payload.base_video_path, payload.duration_sec)
    slots = [asdict(s) for s in payload.slots] if payload.slots else detected_slots
    eff_mix: Optional[dict[str, int | float | bool]] = (
        asdict(payload.audio_mix) if payload.audio_mix is not None else None
    )
    tpl = await repo.create_template(
        channel_id=channel_id, title=payload.title.strip(), base_video_path=payload.base_video_path.strip(),
        duration_sec=detected_dur, slots=slots, narration_script=payload.narration_script.strip(),
        voice_id=payload.voice_id.strip() or "21m00Tcm4TlvDq8ikWAM", mode=payload.mode,
        audio_mix=eff_mix, subtitle_style=asdict(payload.subtitle_style) if payload.subtitle_style else None,
        has_original_audio=payload.has_original_audio if payload.has_original_audio is not None else has_orig_audio,
        auto_ducking=payload.auto_ducking if payload.auto_ducking is not None else True,
        bgm_path=payload.bgm_path.strip(),
        template_dna=payload.template_dna,
    )
    return {"template": tpl.to_dict(), "voices": ELEVENLABS_VOICES}


async def ensure_template(
    repo: ChannelRepository, channel_id: str, template_id: str, title: str = "Serbest Kurgu"
) -> Optional[ChannelTemplate]:
    if template_id.startswith("free_") and not re.fullmatch(r"free_[a-zA-Z0-9_-]{1,64}", template_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Geçersiz şablon kimliği")
    tpl = await repo.get_template(channel_id, template_id)
    if tpl is None and template_id.startswith("free_"):
        tpl = await repo.create_template(
            channel_id=channel_id, title=title or "Serbest Kurgu", base_video_path="",
            duration_sec=30.0, slots=default_template_slots(30.0), template_id=template_id,
        )
    return tpl


async def _apply_template_update(
    channel_id: str, template_id: str, payload: TemplateUpdateRequest, request: Request
) -> dict[str, object]:
    repo = get_channel_repo(request)
    await ensure_template(repo, channel_id, template_id, title=payload.title or "Serbest Kurgu")
    mix_dict: Optional[dict[str, int | float | bool]] = (
        asdict(payload.audio_mix) if payload.audio_mix is not None else None
    )
    updated = await repo.update_template(
        channel_id, template_id, title=payload.title, duration_sec=payload.duration_sec,
        slots=[asdict(s) for s in payload.slots] if payload.slots is not None else None,
        narration_script=payload.narration_script, subtitle_cues=payload.subtitle_cues, voice_id=payload.voice_id,
        mode=payload.mode, audio_mix=mix_dict,
        subtitle_style=asdict(payload.subtitle_style) if payload.subtitle_style is not None else None,
        has_original_audio=payload.has_original_audio, auto_ducking=payload.auto_ducking,
        bgm_path=payload.bgm_path, template_dna=payload.template_dna,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Şablon bulunamadı")
    return {"template": updated.to_dict()}


@router.patch("/channels/{channel_id}/templates/{template_id}")
async def patch_channel_template(channel_id: str, template_id: str, payload: TemplateUpdateRequest, request: Request) -> dict[str, object]:
    return await _apply_template_update(channel_id, template_id, payload, request)


@router.post("/channels/{channel_id}/templates/{template_id}/update")
async def update_channel_template(channel_id: str, template_id: str, payload: TemplateUpdateRequest, request: Request) -> dict[str, object]:
    return await _apply_template_update(channel_id, template_id, payload, request)


@router.delete("/channels/{channel_id}/templates/{template_id}")
async def delete_channel_template(channel_id: str, template_id: str, request: Request) -> dict[str, str]:
    if not await get_channel_repo(request).delete_template(channel_id, template_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Silinecek şablon bulunamadı")
    return {"status": "deleted", "template_id": template_id}
