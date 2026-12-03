from __future__ import annotations

import base64
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
import shutil
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
import structlog

from services.core.hustler.api.auth import verify_token
from services.core.hustler.api.routes.channel_schemas import (
    STUDIO_VOICES, MediaAssetCreateRequest, MediaUploadRequest,
    TemplateCreateRequest, TemplateFromUrlRequest, TemplateUpdateRequest, TtsPreviewRequest, get_channel_repo,
)
from services.core.hustler.api.routes.pipeline import _resolve_env_key
from services.core.hustler.generators.sfx_synthesizer import SFX_SPECS, ensure_sfx_pack
from services.core.hustler.infrastructure.edge_tts_adapter import EDGE_VOICES
from services.core.hustler.infrastructure.elevenlabs_voices import fetch_elevenlabs_voices, voice_settings_cache_suffix
from services.core.hustler.infrastructure.gemini_tts_adapter import GEMINI_VOICES
from services.core.hustler.infrastructure.youtube_downloader import YouTubeDownloader
from services.core.hustler.providers.transcript import TranscriptProvider, TranscriptSegment
from services.core.hustler.services.channel_profile import ChannelProfile, build_channel_nle_presets, build_channel_profile
from services.core.hustler.services.format_recipe import build_format_recipe
from services.core.hustler.services.template_audio_extractor import extract_template_audio_stems
from services.core.hustler.services.video_transcriber import extract_video_transcript
from services.core.hustler.services.template_deconstructor import (  # noqa: F401 - re-export compatibility
    _analyze_frames_vision as _analyze_frames_vision, _build_slot_item as _build_slot_item,
    _detect_scene_cuts as _detect_scene_cuts, _extract_sample_frames as _extract_sample_frames,
    _probe_media_meta as _probe_media_meta, _resolve_video_file as _resolve_video_file,
    _slot_sfx_for_cut as _slot_sfx_for_cut, align_transcript_to_slots as align_transcript_to_slots,
    build_template_cues as build_template_cues, deconstruct_template_video as deconstruct_template_video,
    deconstruct_template_video_v2 as deconstruct_template_video_v2, default_template_slots as default_template_slots,
)
from services.core.hustler.storage.channels import Channel, ChannelRepository, ChannelTemplate

logger = structlog.get_logger()
router = APIRouter(dependencies=[Depends(verify_token)])

_ALLOWED_MEDIA_EXTS: set[str] = {
    ".mp4", ".mov", ".webm", ".mkv", ".avi", ".mp3", ".wav", ".m4a", ".png", ".jpg", ".jpeg", ".webp",
}


async def get_or_build_channel_profile(
    repo: ChannelRepository, channel: Channel, request: Request, force_refresh: bool = False
) -> ChannelProfile:
    import services.core.hustler.api.routes.channels as ch_routes

    prev_style_dna: Optional[dict[str, object]] = None
    if channel.profile_json:
        try:
            data = json.loads(channel.profile_json)
            if isinstance(data, dict):
                if not force_refresh:
                    return ChannelProfile.from_dict(data)
                raw_dna = data.get("default_style_dna")
                if isinstance(raw_dna, dict):
                    prev_style_dna = {str(k): v for k, v in raw_dna.items()}
        except Exception:
            pass
    live_stats: Optional[dict[str, object]] = None
    try:
        live_stats = await ch_routes.fetch_channel_live_stats(channel.channel_url)
    except Exception as e:
        logger.warning("live_stats_fetch_failed_for_profile", error=str(e), channel_id=channel.id)
    profile = await build_channel_profile(channel, live_stats=live_stats, llm=ch_routes._resolve_chat_llm(request))
    if prev_style_dna is not None:
        prof_dict = profile.to_dict()
        prof_dict["default_style_dna"] = prev_style_dna
        profile = ChannelProfile.from_dict(prof_dict)
    await repo.save_profile(channel.id, json.dumps(profile.to_dict(), ensure_ascii=False))
    return profile


async def _require_channel(repo: ChannelRepository, channel_id: str) -> Channel:
    channel = await repo.get_by_id(channel_id)
    if channel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Kanal bulunamadı: {channel_id}")
    return channel


def _channel_media_dir(channel_id: str, *sub: str) -> Path:
    safe_ch = re.sub(r"[^a-zA-Z0-9_-]", "_", channel_id) or "default"
    target = Path("assets/channel_media", safe_ch, *sub)
    target.mkdir(parents=True, exist_ok=True)
    return target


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
    media_dir = _channel_media_dir(channel_id)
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
    dur, has_audio, *_ = _probe_media_meta(dest, 15.0)
    return {"stored_path": dest.as_posix(), "duration_sec": dur, "has_original_audio": has_audio}


def _extract_yt_video_id(url: str) -> str:
    for pat in (r"shorts/([a-zA-Z0-9_-]{6,})", r"v=([a-zA-Z0-9_-]{6,})", r"youtu\.be/([a-zA-Z0-9_-]{6,})"):
        m = re.search(pat, url)
        if m:
            return m.group(1)
    clean = re.sub(r"[^a-zA-Z0-9_-]", "", Path(url).stem)
    return clean[:16] if len(clean) >= 6 else "shorts_clone"


async def _download_template_video(channel_id: str, url: str) -> str:
    dl_dir = _channel_media_dir(channel_id)
    try:
        path_str = await YouTubeDownloader(download_dir=dl_dir.as_posix(), timeout_sec=90.0).download(url, kind="video")
    except Exception as exc:
        logger.warning("template_url_download_failed", channel_id=channel_id, url=url[:120], error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Kaynak video indirilemedi: {str(exc)[:120]}",
        ) from exc
    if not path_str or not Path(path_str).is_file() or Path(path_str).stat().st_size <= 0:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Kaynak video indirilemedi.")
    return Path(path_str).as_posix()


async def _fetch_transcript_with_stt(
    video_id: str, video_path: str = "", extract_audio_stt: bool = True
) -> tuple[str, list[TranscriptSegment]]:
    try:
        res = await TranscriptProvider(target_language="tr").get_transcript(video_id)
        if res.text and res.text.strip():
            return res.text.strip(), res.segments
    except Exception:
        pass
    if extract_audio_stt and video_path:
        txt, segs = await extract_video_transcript(video_path, target_language="tr")
        if txt:
            return txt, segs
    return "", []


def _extract_stems_into_dna(channel_id: str, video_path: str, dna: dict[str, object]) -> None:
    vf = _resolve_video_file(video_path)
    if vf is None:
        return
    stems = extract_template_audio_stems(vf, _channel_media_dir(channel_id, "stems"))
    if not stems.get("has_audio"):
        return
    raw_prof = stems.get("audio_profile")
    prof = {str(k): v for k, v in raw_prof.items()} if isinstance(raw_prof, dict) else {}
    dna["audio_profile"] = prof
    if isinstance(prof.get("waveform_peaks"), list):
        dna["waveform_peaks"] = prof["waveform_peaks"]


def _finalize_recipe_cues(
    dna: dict[str, object], dur: float, slots: list[dict[str, object]],
    segments: list[TranscriptSegment], narration: str, fallback_narration: str = "",
) -> tuple[list[dict[str, object]], list[dict[str, object]], str]:
    cues: list[dict[str, object]] = []
    out_narration = narration or fallback_narration
    if narration:
        slots, cues = align_transcript_to_slots(slots, segments, narration, dur)
    elif any(str(s.get("subtitle") or "").strip() for s in slots):
        cues = [{"index": i + 1, "start_sec": float(str(s.get("start_sec", 0.0))), "end_sec": float(str(s.get("end_sec", 1.0))), "text": str(s.get("subtitle") or "")} for i, s in enumerate(slots)]
        out_narration = " ".join(str(s.get("subtitle") or "").strip() for s in slots if str(s.get("subtitle") or "").strip())
    dna["recipe"] = build_format_recipe(dur, slots, dna, out_narration)
    return slots, cues, out_narration


@router.post("/channels/{channel_id}/templates/from-url", status_code=status.HTTP_201_CREATED)
async def create_template_from_url(channel_id: str, payload: TemplateFromUrlRequest, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    await _require_channel(repo, channel_id)
    video_id = _extract_yt_video_id(payload.url.strip())
    video_path = await _download_template_video(channel_id, payload.url.strip())
    narration, segments = await _fetch_transcript_with_stt(video_id, video_path, payload.extract_audio_stt)
    detected_dur, slots, has_orig_audio, dna, sub_style = await deconstruct_template_video_v2(
        video_path, payload.duration_sec, narration=narration, sensitivity=payload.sensitivity, segments=segments
    )
    _extract_stems_into_dna(channel_id, video_path, dna)
    slots, cues, narration = _finalize_recipe_cues(dna, detected_dur, slots, segments, narration)
    tpl = await repo.create_template(
        channel_id=channel_id, title=payload.title.strip() or f"Shorts Klon #{video_id[:8]}",
        base_video_path=video_path, duration_sec=detected_dur, slots=slots,
        narration_script=narration, mode="broll", subtitle_style=sub_style,
        has_original_audio=has_orig_audio, bgm_path="", template_dna=dna,
    )
    if cues:
        tpl = await repo.update_template(channel_id, tpl.id, subtitle_cues=cues) or tpl
    return {"template": tpl.to_dict(), "extracted_cuts": len(slots), "transcript_found": bool(narration)}


async def get_sfx_pack(request: Request) -> dict[str, object]:
    """Dahili telifsiz geçiş SFX paketini garanti eder ve yerel dosya yollarını döndürür."""
    _ = get_channel_repo(request)
    pack = ensure_sfx_pack()
    return {"sfx": [{"id": sfx_id, "label": label, "duration_sec": dur, "path": pack[sfx_id].as_posix()} for sfx_id, label, dur in SFX_SPECS]}


async def preview_tts_voice(payload: TtsPreviewRequest, request: Request) -> dict[str, object]:
    """Kısa örnek metinle stüdyo ses seçicisi için önizleme sesi üretir."""
    from services.core.hustler.api.routes.pipeline import AudioRequest, generate_audio

    sample = (payload.text or "").strip()[:140] or "Merhaba, bu ses Hustler Shorts stüdyosu için hazırlandı."
    voice = (payload.voice_id or "edge:tr-TR-EmelNeural").strip() or "edge:tr-TR-EmelNeural"
    cfg_sfx = voice_settings_cache_suffix(payload.voice_settings)
    digest = hashlib.sha256(f"{voice}::{cfg_sfx}:::{sample}".encode("utf-8")).hexdigest()[:10]
    res = await generate_audio(
        AudioRequest(script_id=f"preview_{digest}", text=sample, voice_id=voice, voice_settings=payload.voice_settings),
        request,
    )
    return {
        "audio_path": str(res.get("audio_path") or ""),
        "tts_mode": str(res.get("tts_mode") or "fallback"),
        "tts_notice": str(res.get("tts_notice") or ""),
    }


@router.get("/channels/{channel_id}/templates")
async def list_channel_templates(channel_id: str, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    channel = await _require_channel(repo, channel_id)
    profile = await get_or_build_channel_profile(repo, channel, request, force_refresh=False)
    templates = await repo.list_templates(channel_id)
    eleven_key = _resolve_env_key("ELEVENLABS_API_KEY")
    el_voices = await fetch_elevenlabs_voices(eleven_key) if eleven_key else []
    voices = [*GEMINI_VOICES, *EDGE_VOICES, *el_voices] if el_voices else STUDIO_VOICES
    return {
        "channel_id": channel_id, "templates": [t.to_dict() for t in templates],
        "presets": build_channel_nle_presets(profile), "voices": voices,
        "elevenlabs_configured": bool(eleven_key),
        "elevenlabs_voice_count": len(el_voices),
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
    await _require_channel(repo, channel_id)
    if not payload.base_video_path.strip() and not payload.slots:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Şablon için kaynak video veya en az bir sahne slotu gerekir.",
        )
    narration = payload.narration_script.strip()
    segments: list[TranscriptSegment] = []
    if not narration and payload.base_video_path.strip() and Path(payload.base_video_path.strip()).is_file():
        narration, segments = await extract_video_transcript(payload.base_video_path.strip(), target_language="tr")
    detected_dur, detected_slots, has_orig_audio, auto_dna, auto_sub = await deconstruct_template_video_v2(
        payload.base_video_path, payload.duration_sec, narration=narration, segments=segments
    )
    eff_dna = dict(payload.template_dna) if payload.template_dna is not None else dict(auto_dna)
    _extract_stems_into_dna(channel_id, payload.base_video_path, eff_dna)
    eff_slots = [asdict(s) for s in payload.slots] if payload.slots else detected_slots
    cues = build_template_cues(narration, detected_dur) if narration else []
    if narration and not payload.slots:
        eff_slots, cues = align_transcript_to_slots(eff_slots, segments, narration, detected_dur)
    if "recipe" not in eff_dna:
        eff_dna["recipe"] = build_format_recipe(detected_dur, eff_slots, eff_dna, narration)
    eff_mix: Optional[dict[str, int | float | bool]] = asdict(payload.audio_mix) if payload.audio_mix is not None else None
    default_vid = "21m00Tcm4TlvDq8ikWAM" if _resolve_env_key("ELEVENLABS_API_KEY") else "edge:tr-TR-EmelNeural@shorts_energetic"
    tpl = await repo.create_template(
        channel_id=channel_id, title=payload.title.strip(), base_video_path=payload.base_video_path.strip(),
        duration_sec=detected_dur, slots=eff_slots, narration_script=narration,
        voice_id=payload.voice_id.strip() or default_vid, mode="broll",
        audio_mix=eff_mix,
        subtitle_style=asdict(payload.subtitle_style) if payload.subtitle_style is not None else auto_sub,
        has_original_audio=payload.has_original_audio if payload.has_original_audio is not None else has_orig_audio,
        auto_ducking=payload.auto_ducking if payload.auto_ducking is not None else True,
        bgm_path=payload.bgm_path.strip(),
        template_dna=eff_dna,
    )
    if cues:
        tpl = await repo.update_template(channel_id, tpl.id, subtitle_cues=cues) or tpl
    return {"template": tpl.to_dict(), "voices": STUDIO_VOICES}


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
    mix_dict: Optional[dict[str, int | float | bool]] = asdict(payload.audio_mix) if payload.audio_mix is not None else None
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


@router.post("/channels/{channel_id}/templates/{template_id}/deconstruct")
async def deconstruct_channel_template(channel_id: str, template_id: str, request: Request) -> dict[str, object]:
    """Mevcut şablonun kaynak videosunu sahne kesimleri + zaman damgalı konuşma altyazılarıyla yeniden söker."""
    repo = get_channel_repo(request)
    tpl = await repo.get_template(channel_id, template_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Şablon bulunamadı")
    vfile = _resolve_video_file(tpl.base_video_path)
    if vfile is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Yeniden sökmek için kaynak video dosyası bulunamadı.")
    narration, segments = await extract_video_transcript(vfile.as_posix(), target_language="tr")
    detected_dur, slots, has_orig_audio, dna, sub_style = await deconstruct_template_video_v2(
        vfile.as_posix(), tpl.duration_sec, narration=narration, segments=segments
    )
    _extract_stems_into_dna(channel_id, vfile.as_posix(), dna)
    slots, cues, narration = _finalize_recipe_cues(dna, detected_dur, slots, segments, narration, tpl.narration_script)
    updated = await repo.update_template(
        channel_id, template_id, duration_sec=detected_dur, slots=slots,
        narration_script=narration, subtitle_cues=cues if cues else None, subtitle_style=sub_style,
        has_original_audio=has_orig_audio, template_dna=dna,
    )
    return {"template": (updated or tpl).to_dict(), "extracted_cuts": len(slots), "transcript_found": bool(narration)}


@router.get("/channels/{channel_id}/assets")
async def list_channel_media_assets(channel_id: str, request: Request, kind: Optional[str] = None) -> dict[str, object]:
    repo = get_channel_repo(request)
    await _require_channel(repo, channel_id)
    assets = await repo.list_media_assets(channel_id, asset_kind=kind.strip() if kind else None)
    return {"assets": [asdict(a) for a in assets]}


@router.post("/channels/{channel_id}/assets", status_code=status.HTTP_201_CREATED)
async def create_channel_media_asset(channel_id: str, payload: MediaAssetCreateRequest, request: Request) -> dict[str, object]:
    repo = get_channel_repo(request)
    await _require_channel(repo, channel_id)
    src = _validate_media_upload(payload.file_path, payload.file_path)
    if src is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Geçersiz dosya yolu")
    pool_dir = _channel_media_dir(channel_id, "pool")
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", src.name) or "asset.mp4"
    dest = pool_dir / f"{payload.asset_kind}_{safe_name}"
    if src.resolve() != dest.resolve():
        shutil.copy2(src, dest)
    dur, has_audio, *_ = _probe_media_meta(dest, 0.0)
    lbl = payload.label.strip() or src.stem.replace("_", " ").replace("-", " ")
    asset = await repo.add_media_asset(
        channel_id=channel_id, asset_kind=payload.asset_kind, label=lbl,
        file_path=dest.as_posix(), tags=payload.tags, duration_sec=dur, has_audio=has_audio,
    )
    return {"asset": asdict(asset)}


@router.delete("/channels/{channel_id}/assets/{asset_id}")
async def delete_channel_media_asset(channel_id: str, asset_id: str, request: Request) -> dict[str, str]:
    if not await get_channel_repo(request).delete_media_asset(channel_id, asset_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medya varlığı bulunamadı")
    return {"status": "deleted", "asset_id": asset_id}
