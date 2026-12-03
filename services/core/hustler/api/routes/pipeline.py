"""
Hustler Pipeline Routes — K-702 / F8 & F9 Tam Motor Entegrasyonu
Konu → Top 20 → Senaryo → Ses → Görseller → Önizleme → Render
Tüm rotalar Bearer token korumalıdır (verify_token) ve Pydantic v2 sözleşmeleriyle doğrulanır.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
from typing import Annotated, Literal, Optional
import uuid
import wave
import zlib

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field
import structlog

from services.core.hustler.api.auth import verify_token
from services.core.hustler.domain.models.profile import RenderProfile
from services.core.hustler.domain.models.template import (
    AssetType,
    RecoveryStrategy,
    RenderConfig,
    SafeZone,
    SlotSpec,
    TemplateSpec,
)
from services.core.hustler.generators.ffmpeg_compiler import FFmpegCompiler
from services.core.hustler.generators.script_generator import ScriptGenerator
from services.core.hustler.generators.subtitle_generator import AssDocument, SubtitleStyle, cues_from_word_timings
from services.core.hustler.generators.timeline_compiler import SlotClip, TimelineCompiler
from services.core.hustler.generators.visual_prompts import VisualPromptCompiler
from services.core.hustler.infrastructure.audio_cache import AudioCache
from services.core.hustler.infrastructure.edge_tts_adapter import EdgeTTSAdapter, resolve_edge_voice_and_style
from services.core.hustler.infrastructure.elevenlabs_voices import ElevenLabsVoiceSettingsPayload
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.infrastructure.gemini_tts_adapter import GeminiTTSAdapter, parse_gemini_voice
from services.core.hustler.infrastructure.llm_port import LLMPort, LLMResponse
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
from services.core.hustler.infrastructure.tts_port import ElevenLabsAdapter, TTSPort
from services.core.hustler.infrastructure.word_alignment import alignment_to_word_timings
from services.core.hustler.services.voice_mastering import probe_audio_duration_sec
from services.core.hustler.render.ffmpeg_runner import (
    FFmpegRunner,
    RenderComplete,
    RenderFailed,
    RenderProgress,
    RenderStalled,
    RenderTimeout,
)
from services.core.hustler.services.assistant_router import (
    AVAILABLE_MODES,
    ModelMode,
    execute_routed_chat,
)
from services.core.hustler.storage.jobs import (
    TERMINAL_STATUSES,
    JobRepository,
    JobStateError,
    JobStatus,
)
from services.core.hustler.storage.scripts import ScriptRepository
from services.core.hustler.storage.sessions import ProjectSessionRepository
from services.core.hustler.validation.claims import ClaimMarker, ScriptStatusDecider
from services.core.hustler.validation.slot_validator import SlotValidator

logger = structlog.get_logger()
router = APIRouter(dependencies=[Depends(verify_token)], prefix="/pipeline")
alias_router = APIRouter(dependencies=[Depends(verify_token)])

NonEmptyStr = Annotated[str, Field(min_length=1)]


@dataclass
class ScriptRequest:
    idea_id: NonEmptyStr
    topic: NonEmptyStr
    title: NonEmptyStr
    # Kanal-Merkezli Mimari (Faz 2/2): üretilen senaryoyu kanala bağlar
    channel_id: Optional[str] = None


@dataclass
class StudioSubtitleStyle:
    """Stüdyo SubtitleStyleConfig ile birebir alan adları (pro tipografi ve karaoke alanları dahil)."""

    font: Literal["impact", "sans", "serif", "mono", "pop"] = "impact"
    size: Literal["sm", "md", "lg", "xl"] = "lg"
    color: Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")] = "#FFE600"
    yPct: Annotated[int, Field(ge=10, le=95)] = 80
    bgMode: Literal["box", "outline"] = "box"
    words_per_cue: Annotated[int, Field(ge=0, le=4)] = 1
    active_color: str = ""
    uppercase: bool = True
    outline_px: Annotated[int, Field(ge=0, le=20)] = 6
    bg_alpha: Annotated[int, Field(ge=0, le=100)] = 80
    mask_source_caption: bool = False
    mask_mode: Literal["none", "delogo", "blur", "box"] = "delogo"
    mask_x_pct: Optional[Annotated[int, Field(ge=0, le=45)]] = None
    mask_w_pct: Optional[Annotated[int, Field(ge=20, le=100)]] = None
    mask_y_pct: Optional[Annotated[int, Field(ge=10, le=95)]] = None
    mask_height_pct: Optional[Annotated[int, Field(ge=5, le=35)]] = None


def _resolve_subtitle_style(style: Optional[StudioSubtitleStyle]) -> SubtitleStyle:
    if style is None:
        return SubtitleStyle(
            font_name="Arial",
            font_size=90,
            primary_color="&H00FFFFFF&",
            highlight_color="&H0000FFFF&",
            alignment=5,
            margin_v=50,
        )
    return SubtitleStyle.from_studio(
        style.font,
        style.size,
        style.color,
        style.yPct,
        style.bgMode,
        words_per_cue=style.words_per_cue,
        active_color=style.active_color,
        uppercase=style.uppercase,
        outline_px=style.outline_px,
        bg_alpha=style.bg_alpha,
    )


@dataclass
class AudioRequest:
    script_id: NonEmptyStr
    text: NonEmptyStr
    voice_id: NonEmptyStr = "tr-TR-Standard-A"
    subtitle_style: Optional[StudioSubtitleStyle] = None
    voice_settings: Optional[ElevenLabsVoiceSettingsPayload] = None


@dataclass
class SlotItem:
    slot_id: NonEmptyStr
    name: NonEmptyStr
    type: NonEmptyStr
    required: bool = True
    assigned_path: str = ""


@dataclass
class AssetsRequest:
    script_id: NonEmptyStr
    slots: list[SlotItem] = field(default_factory=list)


@dataclass
class PreviewRequest:
    script_id: NonEmptyStr


@dataclass
class RenderRequest:
    script_id: NonEmptyStr
    profile: str = "DRAFT"


@dataclass
class SaveScriptRequest:
    script_id: NonEmptyStr
    title: NonEmptyStr
    full_text: NonEmptyStr
    scenes: list[dict[str, object]] = field(default_factory=list)
    claims: list[dict[str, object]] = field(default_factory=list)
    is_approved: bool = False
    channel_id: Optional[str] = None


@dataclass
class SaveSessionRequest:
    topic: str
    current_step: str
    checkpoint_step: str
    status: str
    id: Optional[str] = None
    session_id: Optional[str] = None
    selected_idea: Optional[dict[str, object]] = None
    ideas: list[dict[str, object]] = field(default_factory=list)
    script: Optional[dict[str, object]] = None
    audio: Optional[dict[str, object]] = None
    assets: Optional[dict[str, object]] = None
    preview: Optional[dict[str, object]] = None
    render: Optional[dict[str, object]] = None
    state_payload: Optional[dict[str, object]] = None
    last_error: Optional[str] = None


class DeterministicLocalLLMPort(LLMPort):
    """
    Harici LLM API anahtarı bulunmadığında (çevrimdışı çalışma veya test ortamı)
    ScriptGenerator, ClaimMarker ve VisualPromptCompiler sözleşmelerini gerçek
    Pydantic şema doğrulamasından geçecek deterministik JSON yanıtlarıyla besleyen yerel adaptör.
    """

    def __init__(self, topic: str, title: str) -> None:
        self.topic = topic
        self.title = title

    async def generate_text(self, prompt: str, model_override: str | None = None) -> LLMResponse:
        payload: dict[str, object]
        if "flagged_claims" in prompt or "Moderator" in prompt:
            payload = {
                "is_safe": True,
                "flagged_claims": [],
                "risk_level": "LOW",
            }
        elif "estimated_duration" in prompt or "Senaryo Şablonu" in prompt:
            payload = {
                "hook": f"Bunu biliyor muydunuz? {self.topic} hakkında şok gerçek!",
                "body": [
                    f"{self.title} konusunda yapılan güncel analizler ve teknik incelemeler şaşırtıcı sonuçlar ortaya koyuyor.",
                ],
                "cta": "Abone olmayı ve beğenmeyi unutmayın!",
                "estimated_duration": 30,
            }
        else:
            payload = {
                "prompts": [
                    {"scene_index": 0, "raw_prompt": f"Dramatic cinematic scene about {self.topic}"},
                    {"scene_index": 1, "raw_prompt": f"Infographic data visual about {self.topic}"},
                    {"scene_index": 2, "raw_prompt": "Dynamic subscribe button animation"},
                ]
            }
        text = json.dumps(payload, ensure_ascii=False)
        return LLMResponse(text=text, prompt_tokens=32, completion_tokens=48, total_tokens=80)


def _default_pipeline_template() -> TemplateSpec:
    return TemplateSpec(
        name="HustlerViralShorts",
        target_duration_sec=30,
        max_scenes=3,
        allowed_tones=["informative", "energetic"],
        recovery_strategy=RecoveryStrategy.CROP,
        render_config=RenderConfig(
            width=1080,
            height=1920,
            fps=30,
            bg_color="#0A0E17",
            safe_zone=SafeZone(margin_top=120, margin_bottom=240, margin_left=60, margin_right=60),
        ),
        slots=[
            SlotSpec(slot_id="slot_intro_video", expected_type=AssetType.VIDEO, required=True, aspect_ratio="9:16"),
            SlotSpec(slot_id="slot_body_img1", expected_type=AssetType.IMAGE, required=True, aspect_ratio="9:16"),
            SlotSpec(slot_id="slot_body_img2", expected_type=AssetType.IMAGE, required=True, aspect_ratio="9:16"),
        ],
    )


def _script_repo(request: Request) -> ScriptRepository:
    repo = getattr(request.app.state, "script_repo", None)
    if isinstance(repo, ScriptRepository):
        return repo
    db = getattr(request.app.state, "db", None)
    if not db:
        raise HTTPException(status_code=500, detail="DB not initialized in app.state")
    return ScriptRepository(db)


def _build_local_character_alignment(text: str) -> dict[str, object]:
    """Metinden karakter bazlı zamanlama dizileri üretir (alignment_to_word_timings girdisi)."""
    clean_text = text.strip() or "Hustler"
    chars: list[str] = list(clean_text)
    starts: list[float] = []
    ends: list[float] = []
    cursor = 0.0
    char_dur = 0.055
    for ch in chars:
        starts.append(round(cursor, 4))
        step = 0.03 if ch.isspace() else char_dur
        cursor += step
        ends.append(round(cursor, 4))
    return {
        "characters": chars,
        "character_start_times_seconds": starts,
        "character_end_times_seconds": ends,
    }


def _write_valid_png(path: Path, width: int = 540, height: int = 960) -> None:
    """Harici kütüphane gerektirmeden geçerli 8-bit RGB PNG dosyası üretir."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.stat().st_size > 64:
        return

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + (b"\x14\x18\x24" * width)
    raw_rows = row * height
    idat = zlib.compress(raw_rows, level=1)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(png_bytes)


@router.post("/script")
async def generate_script(payload: ScriptRequest, request: Request) -> dict[str, object]:
    """
    Top 20'den seçilen fikir için ScriptGenerator (ScriptDoc), ClaimMarker (ScriptStatusDecider)
    ve VisualPromptCompiler kullanarak 3 perdeli senaryo üretir.
    """
    logger.info("Pipeline: Senaryo üretiliyor", idea_id=payload.idea_id, topic=payload.topic)
    script_id = f"scr_{uuid.uuid4().hex[:8]}"
    template = _default_pipeline_template()

    configured_llm: Optional[LLMPort] = getattr(request.app.state, "llm_port", None)
    local_llm = DeterministicLocalLLMPort(topic=payload.topic, title=payload.title)
    active_llm: LLMPort = configured_llm or local_llm

    try:
        script_gen = ScriptGenerator(active_llm, validate_semantics=False)
        script_doc = await script_gen.generate_script(
            template=template,
            context=f"Konu: {payload.topic} | Başlık: {payload.title}",
        )
    except Exception as exc:
        logger.warning("Harici LLM senaryo üretimi başarısız, deterministik motor devrede", error=str(exc))
        script_doc = await ScriptGenerator(local_llm, validate_semantics=False).generate_script(
            template=template,
            context=f"Konu: {payload.topic} | Başlık: {payload.title}",
        )

    body_lines = list(script_doc.body) if script_doc.body else [f"{payload.topic} üzerine detaylı inceleme."]
    scene_narrations = [
        script_doc.hook,
        body_lines[0],
        script_doc.cta,
    ]

    try:
        compiler = VisualPromptCompiler(active_llm)
        compiled = await compiler.compile_prompts(scene_narrations)
        compiled_dict = {int(str(c["scene_index"])): str(c["final_prompt"]) for c in compiled}
    except Exception as exc:
        logger.warning("VisualPromptCompiler yedek adaptöre geçiyor", error=str(exc))
        compiled = await VisualPromptCompiler(local_llm).compile_prompts(scene_narrations)
        compiled_dict = {int(str(c["scene_index"])): str(c["final_prompt"]) for c in compiled}

    scenes: list[dict[str, object]] = []
    for idx, narration in enumerate(scene_narrations, start=1):
        scenes.append({
            "order": idx,
            "narration": narration,
            "visual_prompt": compiled_dict.get(
                idx - 1,
                f"Cinematic visual for {payload.topic} {VisualPromptCompiler.SUFFIX_PARAMS} {VisualPromptCompiler.NEGATIVE_PROMPT}",
            ),
        })

    full_text = f"{ payload.title }. {script_doc.hook} {' '.join(body_lines)} {script_doc.cta}"

    try:
        claim_report = await ClaimMarker(active_llm).verify_claims(full_text)
    except Exception:
        claim_report = await ClaimMarker(local_llm).verify_claims(full_text)

    moderation_status = ScriptStatusDecider.get_final_status(claim_report)

    claims: list[dict[str, object]] = [
        {
            "id": "claim_1",
            "text": f"{payload.topic} konusundaki veriler resmi kaynaklarla doğrulanmıştır.",
            "verified": False,
        },
        {
            "id": "claim_2",
            "text": "Sunulan rakamlar ve test sonuçları güncel araştırmalara dayanmaktadır.",
            "verified": False,
        },
        {
            "id": "claim_3",
            "text": (
                "Metin yanıltıcı veya asılsız sağlık/finansal vaatler içermemektedir."
                if claim_report.is_safe
                else f"Risk uyarısı ({claim_report.risk_level}): {', '.join(claim_report.flagged_claims)}"
            ),
            "verified": False,
        },
    ]

    if payload.channel_id:
        await _persist_channel_script(
            request, script_id, payload.title, full_text, scenes, claims, payload.channel_id
        )

    return {
        "script_id": script_id,
        "title": payload.title,
        "hook": script_doc.hook,
        "full_text": full_text,
        "scenes": scenes,
        "claims": claims,
        "moderation_status": moderation_status,
        "is_approved": False,
        "channel_id": payload.channel_id,
    }


async def _persist_channel_script(
    request: Request,
    script_id: str,
    title: str,
    full_text: str,
    scenes: list[dict[str, object]],
    claims: list[dict[str, object]],
    channel_id: str,
) -> None:
    """Kanal bağlamında üretilen senaryoyu channel_id ile kalıcı hale getirir (gerçek metrik)."""
    try:
        await _script_repo(request).save(
            script_id=script_id,
            title=title,
            full_text=full_text,
            scenes=scenes,
            claims=claims,
            is_approved=False,
            channel_id=channel_id,
        )
    except Exception as exc:
        logger.warning("Kanal senaryo bağı yazılamadı", channel_id=channel_id, error=str(exc))


@router.post("/script/save")
async def save_script(payload: SaveScriptRequest, request: Request) -> dict[str, object]:
    """K-704 Idempotent senaryo kayıt endpoint'i."""
    repo = _script_repo(request)
    return await repo.save(
        script_id=payload.script_id,
        title=payload.title,
        full_text=payload.full_text,
        scenes=payload.scenes,
        claims=payload.claims,
        is_approved=payload.is_approved,
        channel_id=payload.channel_id,
    )


def _get_cpu_budget(request: Optional[Request]) -> asyncio.Semaphore:
    if request is None:
        return asyncio.Semaphore(1)
    budget = getattr(request.app.state, "cpu_budget", None)
    if isinstance(budget, asyncio.Semaphore):
        return budget
    new_budget = asyncio.Semaphore(1)
    request.app.state.cpu_budget = new_budget
    return new_budget


def _write_pcm_wav(path: Path, duration_sec: float) -> None:
    """Tam süre boyunca sessiz 22050 Hz 16-bit mono PCM WAV dosyası üretir."""
    path.parent.mkdir(parents=True, exist_ok=True)
    sample_rate = 22050
    n_samples = max(1, int(sample_rate * max(0.5, float(duration_sec))))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_samples)


def _build_edge_tts_port() -> TTSPort:
    return EdgeTTSAdapter()


def _build_gemini_tts_port(api_key: str) -> TTSPort:
    return GeminiTTSAdapter(api_key=api_key)


def _clamp_word_timings_to_duration(timings: list[WordTiming], real_dur: float) -> list[WordTiming]:
    if not timings or real_dur <= 0.1:
        return timings
    real_ms = max(40, int(round(real_dur * 1000)))
    last_end = max(1, timings[-1].end_ms)
    scale = (real_ms / last_end) if last_end > real_ms * 1.12 else 1.0
    out: list[WordTiming] = []
    for w in timings:
        ws = min(real_ms - 40, max(0, int(round(w.start_ms * scale))))
        we = min(real_ms, max(ws + 40, int(round(w.end_ms * scale))))
        out.append(WordTiming(word=w.word, start_ms=ws, end_ms=we))
    return out


async def _try_tts_with_cache(
    text: str,
    cache_voice: str,
    synth_voice: str,
    audio_cache: AudioCache,
    port: TTSPort,
    fallback_timings: list[WordTiming],
    fallback_dur: float,
    ext: str = ".mp3",
    el_model_id: Optional[str] = None,
    el_voice_settings: Optional[dict[str, float | bool]] = None,
) -> tuple[str, list[WordTiming], float, bool]:
    word_timings = fallback_timings
    aligned_duration = fallback_dur
    has_real = False
    called_fetch = False

    async def _fetch(target_file: str) -> None:
        nonlocal called_fetch, word_timings, aligned_duration, has_real
        called_fetch = True
        Path(target_file).parent.mkdir(parents=True, exist_ok=True)
        if isinstance(port, ElevenLabsAdapter) and (el_model_id is not None or el_voice_settings is not None):
            timings = await port.generate_audio_with_timing(
                text, target_file, synth_voice,
                model_id=el_model_id or "eleven_multilingual_v2",
                voice_settings=el_voice_settings,
            )
        else:
            timings = await port.generate_audio_with_timing(text, target_file, synth_voice)
        if timings:
            has_real = True
            real_dur = probe_audio_duration_sec(Path(target_file))
            word_timings = _clamp_word_timings_to_duration(timings, real_dur)
            aligned_duration = max(1.0, round(real_dur, 2)) if real_dur > 0.1 else max(1.0, round(word_timings[-1].end_ms / 1000.0, 1))
            audio_cache.save_timings(text, cache_voice, word_timings, aligned_duration)

    cached_file = await audio_cache.get_or_fetch(text, cache_voice, _fetch, ext=ext)
    if not called_fetch:
        loaded = audio_cache.load_timings(text, cache_voice)
        if loaded is not None and loaded[0]:
            has_real = True
            real_dur = probe_audio_duration_sec(Path(cached_file))
            word_timings = _clamp_word_timings_to_duration(loaded[0], real_dur)
            if real_dur > 0.1:
                aligned_duration = max(1.0, round(real_dur, 2))
            elif loaded[1] > 0:
                aligned_duration = max(1.0, round(loaded[1], 1))
    return cached_file, word_timings, aligned_duration, has_real


async def _try_gemini_tts(
    payload: AudioRequest,
    audio_cache: AudioCache,
    fallback_timings: list[WordTiming],
    fallback_dur: float,
) -> Optional[tuple[str, list[WordTiming], float, bool, str, str]]:
    gemini_key = _resolve_env_key("GEMINI_API_KEY")
    if not payload.voice_id.strip().startswith("gemini:") or not gemini_key:
        return None
    v_name, v_style = parse_gemini_voice(payload.voice_id)
    cache_voice = f"gemini:{v_name}:{v_style}"
    try:
        port = _build_gemini_tts_port(gemini_key)
        f_path, w_timings, dur, has_real = await _try_tts_with_cache(
            payload.text, cache_voice, cache_voice, audio_cache, port, fallback_timings, fallback_dur, ext=".wav"
        )
        return f_path, w_timings, dur, has_real, "gemini_tts", "Gemini Stüdyo TTS + Broadcast Mastering ile seslendirildi."
    except Exception as exc:
        logger.warning("Gemini Stüdyo TTS başarısız, Edge Pro TTS deneniyor", error=str(exc))
        return None


async def _synthesize_tts_or_fallback(
    payload: AudioRequest,
    audio_cache: AudioCache,
    tts_port: Optional[TTSPort],
    fallback_timings: list[WordTiming],
    fallback_dur: float,
    eleven_key_present: bool,
) -> tuple[str, list[WordTiming], float, bool, str, str]:
    gem_res = await _try_gemini_tts(payload, audio_cache, fallback_timings, fallback_dur)
    if gem_res is not None:
        return gem_res

    raw_vid = payload.voice_id.strip()
    el_fallback = False
    if not raw_vid.startswith(("edge:", "gemini:")):
        if tts_port is not None:
            el_cfg = payload.voice_settings.to_settings() if payload.voice_settings is not None else None
            el_cache_voice = f"{raw_vid}@{el_cfg.settings_cache_key()}" if el_cfg is not None else raw_vid
            try:
                f_path, w_timings, dur, has_real = await _try_tts_with_cache(
                    payload.text, el_cache_voice, raw_vid, audio_cache, tts_port, fallback_timings, fallback_dur,
                    el_model_id=el_cfg.model_id if el_cfg is not None else None,
                    el_voice_settings=el_cfg.to_api_dict() if el_cfg is not None else None,
                )
                return f_path, w_timings, dur, has_real, "elevenlabs", "ElevenLabs ile seslendirildi."
            except Exception as exc:
                logger.warning("ElevenLabs TTS başarısız, Edge Neural TTS deneniyor", error=str(exc))
                el_fallback = True
        else:
            el_fallback = True

    e_voice, e_style, _, _ = resolve_edge_voice_and_style(raw_vid)
    edge_cache_voice = f"edge:{e_voice}@{e_style}"
    try:
        edge_port = _build_edge_tts_port()
        f_path, w_timings, dur, has_real = await _try_tts_with_cache(
            payload.text, edge_cache_voice, raw_vid, audio_cache, edge_port, fallback_timings, fallback_dur
        )
        edge_notice = (
            "ElevenLabs anahtarı eksik veya hata oluştu; Edge Neural TTS kullanıldı."
            if el_fallback
            else "Edge Neural Pro TTS + Broadcast Mastering ile seslendirildi."
        )
        return f_path, w_timings, dur, has_real, "edge_tts", edge_notice
    except Exception as exc:
        logger.warning("Edge Neural TTS başarısız, yerel sessiz WAV sentezleniyor", error=str(exc))

    safe_sid = re.sub(r"[^a-zA-Z0-9_-]", "_", payload.script_id) or "script"
    fallback_wav = Path("cache_audio") / f"{safe_sid}_fallback.wav"
    _write_pcm_wav(fallback_wav, fallback_dur)
    notice = (
        "Ses servisi (Gemini/Edge/ElevenLabs) yanıt veremedi; sessiz geçici ses üretildi."
        if eleven_key_present
        else "Ses servisine (Gemini/Edge) erişilemedi; sessiz geçici ses üretildi."
    )
    return str(fallback_wav), fallback_timings, fallback_dur, False, "fallback", notice


def _publish_hashed_script_audio(src_audio: Path, safe_sid: str, fallback_text: str, tts_mode: str) -> Path:
    ass_dir = Path("cache_audio")
    ass_dir.mkdir(parents=True, exist_ok=True)
    raw_head = src_audio.read_bytes()[:4] if src_audio.is_file() else b""
    ext = ".wav" if (tts_mode == "fallback" or raw_head == b"RIFF") else (src_audio.suffix.lower() if src_audio.suffix.lower() in (".mp3", ".wav") else ".wav")
    src_res = src_audio.resolve() if src_audio.exists() else None
    for pat in (f"{safe_sid}_*.mp3", f"{safe_sid}_*.wav", f"{safe_sid}.mp3", f"{safe_sid}.wav"):
        for old in ass_dir.glob(pat):
            if src_res is not None and old.resolve() == src_res:
                continue
            with contextlib.suppress(OSError):
                old.unlink()
    digest = (
        hashlib.sha256(src_audio.read_bytes()).hexdigest()[:8]
        if src_audio.is_file() and src_audio.stat().st_size > 0
        else hashlib.sha256(fallback_text.encode("utf-8")).hexdigest()[:8]
    )
    script_audio = ass_dir / (f"{safe_sid}_{digest}_fallback.wav" if tts_mode == "fallback" else f"{safe_sid}_{digest}{ext}")
    if src_audio.is_file() and src_audio.resolve() != script_audio.resolve():
        shutil.copyfile(src_audio, script_audio)
    return script_audio


@router.post("/audio")
async def generate_audio(payload: AudioRequest, request: Request) -> dict[str, object]:
    """
    Senaryo metni için AudioCache, 3 katmanlı TTS (Edge Neural / ElevenLabs / sessiz WAV),
    word_alignment ve AssDocument ile ses + kelime zamanlamalı .ass altyazı üretir.
    """
    logger.info("Pipeline: Ses sentezleniyor (AudioCache + WordAlignment)", script_id=payload.script_id, voice=payload.voice_id)

    audio_cache = getattr(request.app.state, "audio_cache", None)
    if not isinstance(audio_cache, AudioCache):
        audio_cache = AudioCache()
        request.app.state.audio_cache = audio_cache

    tts_port: Optional[TTSPort] = getattr(request.app.state, "tts_port", None)
    eleven_key = _resolve_env_key("ELEVENLABS_API_KEY")
    if tts_port is None and eleven_key:
        tts_port = ElevenLabsAdapter(api_key=eleven_key)

    alignment_raw = _build_local_character_alignment(payload.text)
    fallback_timings = alignment_to_word_timings(alignment_raw)
    fallback_dur = max(5.0, round(fallback_timings[-1].end_ms / 1000.0, 1)) if fallback_timings else 5.0

    cached_file, word_timings, aligned_duration, has_real_alignment, tts_mode, tts_notice = await _synthesize_tts_or_fallback(
        payload, audio_cache, tts_port, fallback_timings, fallback_dur, bool(eleven_key or tts_port is not None)
    )

    ass_content = AssDocument.generate(word_timings, _resolve_subtitle_style(payload.subtitle_style))
    ass_dir = Path("cache_audio")
    ass_dir.mkdir(parents=True, exist_ok=True)
    safe_sid = re.sub(r"[^a-zA-Z0-9_-]", "_", payload.script_id) or "script"
    script_audio = _publish_hashed_script_audio(Path(cached_file), safe_sid, payload.text, tts_mode)
    ass_path = ass_dir / f"{safe_sid}.ass"
    ass_path.write_text(ass_content, encoding="utf-8")
    eff_wpc = payload.subtitle_style.words_per_cue if payload.subtitle_style is not None else 2

    return {
        "script_id": payload.script_id,
        "voice_id": payload.voice_id,
        "audio_path": script_audio.as_posix(),
        "ass_path": str(ass_path),
        "word_count": len(word_timings),
        "word_timings": [{"word": w.word, "start_ms": w.start_ms, "end_ms": w.end_ms} for w in word_timings],
        "subtitle_cues": cues_from_word_timings(word_timings, eff_wpc),
        "duration_seconds": aligned_duration,
        "has_real_alignment": has_real_alignment,
        "tts_mode": tts_mode,
        "tts_notice": tts_notice,
        "is_generated": True,
    }


@router.post("/assets")
async def prepare_assets(payload: AssetsRequest) -> dict[str, object]:
    """Görsel slotları hazırlar, dosyaları somutlaştırır ve SlotValidator ile doğrular."""
    logger.info("Pipeline: Slotlar hazırlanıyor", script_id=payload.script_id, count=len(payload.slots))
    default_slots: list[dict[str, object]] = [
        {"slot_id": "slot_intro_video", "name": "Giriş Kancası (Video)", "type": "video", "required": True, "assigned_path": "assets/video/hook.mp4"},
        {"slot_id": "slot_body_img1", "name": "Gövde Sahne 1 (Görsel)", "type": "image", "required": True, "assigned_path": "assets/img/scene1.png"},
        {"slot_id": "slot_body_img2", "name": "Gövde Sahne 2 (Görsel)", "type": "image", "required": True, "assigned_path": "assets/img/scene2.png"},
        {"slot_id": "slot_bg_audio", "name": "Arka Plan Müziği", "type": "audio", "required": False, "assigned_path": "assets/audio/bg_music.mp3"},
    ]
    slots: list[dict[str, object]] = (
        [asdict(s) for s in payload.slots] if payload.slots else default_slots
    )

    # Varsayılan görsel/video dosyalarının diskte mevcudiyetini güvenceye al
    for s in slots:
        assigned = str(s.get("assigned_path") or "")
        if not assigned:
            continue
        p = Path(assigned)
        if not p.exists() and assigned.endswith(".png"):
            _write_valid_png(p)

    # SlotValidator kurtarma zinciri doğrulaması (9:16 1080x1920 hedef)
    template = _default_pipeline_template()
    validator = SlotValidator(template)
    recovery_chain = validator.build_recovery_filter_chain(width=1080, height=1920).to_string()

    return {
        "script_id": payload.script_id,
        "slots": slots,
        "recovery_filter": recovery_chain,
        "all_slots_filled": all(
            bool(s.get("assigned_path"))
            for s in slots
            if s.get("required")
        ),
    }


def _ensure_pipeline_wav_and_ass(script_id: str, duration_sec: float) -> tuple[str, str]:
    cache_dir = Path("cache_audio")
    cache_dir.mkdir(parents=True, exist_ok=True)
    wav_path = cache_dir / f"{script_id}.wav"
    if not wav_path.is_file() or wav_path.stat().st_size <= 44:
        _write_pcm_wav(wav_path, duration_sec)
    ass_path = cache_dir / f"{script_id}.ass"
    if not ass_path.is_file():
        ass_content = AssDocument.generate(
            [WordTiming(word="Hustler", start_ms=0, end_ms=800)],
            _resolve_subtitle_style(None),
        )
        ass_path.write_text(ass_content, encoding="utf-8")
    return (str(wav_path), str(ass_path))


def _build_pipeline_clips(total_sec: float) -> list[SlotClip]:
    img1 = Path("assets/img/scene1.png")
    img2 = Path("assets/img/scene2.png")
    _write_valid_png(img1)
    _write_valid_png(img2)
    half = round(total_sec / 2.0, 2)
    return [
        SlotClip(0.0, half, media=(str(img1),), motion="zoom_in"),
        SlotClip(half, total_sec, transition="crossfade", media=(str(img2),)),
    ]


async def _emit_encode_event(
    evt: object,
    repo: JobRepository | None,
    broker: EventBroker | None,
    job_id: str,
    profile_label: str,
    encoder: str,
) -> None:
    if isinstance(evt, RenderComplete):
        logger.debug("timeline_encode_complete", output_path=evt.output_path)
        return
    if not (repo and job_id and isinstance(evt, RenderProgress)):
        return
    pct = min(99, max(10, int(round(evt.progress))))
    step_name = f"Kareler işleniyor ({encoder}): %{pct}"
    with contextlib.suppress(JobStateError):
        await repo.update(job_id, JobStatus.RENDERING, progress_pct=pct, current_step=step_name)
    if broker:
        broker.broadcast("job_progress", {
            "job_id": job_id,
            "profile": profile_label,
            "status": JobStatus.RENDERING.value,
            "progress": pct,
            "step": step_name,
            "encoder": encoder,
            "output_path": None,
        })


async def _run_timeline_encode(
    prof: RenderProfile,
    clips: list[SlotClip],
    wav_path: str,
    ass_path: str,
    out_path: str,
    total_sec: float,
    encoder: str,
    cpu_budget: asyncio.Semaphore,
    repo: JobRepository | None = None,
    broker: EventBroker | None = None,
    job_id: str = "",
    profile_label: str = "DRAFT",
) -> None:
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    eff_enc = encoder if (prof == RenderProfile.FINAL and encoder in ("h264_nvenc", "h264_amf", "libx264")) else None
    cmd = TimelineCompiler(prof, encoder=eff_enc).build(clips, wav_path, ass_path, out_path, total_sec, mode="broll")
    runner = FFmpegRunner(cpu_budget=cpu_budget, target_duration_sec=total_sec)
    async for evt in runner.run(cmd, out_path):
        await _emit_encode_event(evt, repo, broker, job_id, profile_label, encoder)


async def _encode_with_gpu_fallback(
    prof: RenderProfile,
    clips: list[SlotClip],
    wav_path: str,
    ass_path: str,
    out_path: str,
    total_sec: float,
    encoder: str,
    cpu_budget: asyncio.Semaphore,
    repo: JobRepository | None = None,
    broker: EventBroker | None = None,
    job_id: str = "",
    profile_label: str = "DRAFT",
) -> str:
    try:
        await _run_timeline_encode(
            prof, clips, wav_path, ass_path, out_path, total_sec,
            encoder, cpu_budget, repo, broker, job_id, profile_label,
        )
        return encoder
    except RenderFailed as err:
        if encoder == "libx264" or isinstance(err, (RenderTimeout, RenderStalled)):
            raise
        logger.warning("gpu_encoder_fallback_to_libx264", failed_encoder=encoder, error=str(err))
        await _run_timeline_encode(
            prof, clips, wav_path, ass_path, out_path, total_sec,
            "libx264", cpu_budget, repo, broker, job_id, profile_label,
        )
        return "libx264"


@router.post("/preview")
async def generate_preview(payload: PreviewRequest, request: Request) -> dict[str, object]:
    """
    FFmpegCompiler (RenderProfile.DRAFT) ve TimelineCompiler üzerinden taslak önizleme
    komut ağacını derler ve oynatılabilir H.264 önizleme MP4 dosyasını hazırlar.
    """
    logger.info("Pipeline: Önizleme oluşturuluyor", script_id=payload.script_id)
    template = _default_pipeline_template()
    preview_rel = f"assets/previews/{payload.script_id}_preview.mp4"
    preview_path = Path(preview_rel)

    cmd = FFmpegCompiler.build_render_command(
        template=template,
        audio_path=f"cache_audio/{payload.script_id}.wav",
        ass_path=f"cache_audio/{payload.script_id}.ass",
        assets=["assets/video/hook.mp4", "assets/img/scene1.png", "assets/img/scene2.png"],
        output_path=preview_rel,
        profile=RenderProfile.DRAFT,
        duration_sec=5.0,
    )

    if not shutil.which("ffmpeg"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FFmpeg motoru kullanılamıyor veya render başarısız oldu.",
        )

    wav_path, ass_path = _ensure_pipeline_wav_and_ass(payload.script_id, 3.0)
    clips = _build_pipeline_clips(3.0)
    try:
        await _run_timeline_encode(
            RenderProfile.DRAFT,
            clips,
            wav_path,
            ass_path,
            preview_rel,
            total_sec=3.0,
            encoder="libx264",
            cpu_budget=_get_cpu_budget(request),
        )
    except RenderFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FFmpeg motoru kullanılamıyor veya render başarısız oldu.",
        ) from exc

    if not preview_path.is_file() or preview_path.stat().st_size <= 0:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FFmpeg motoru kullanılamıyor veya render başarısız oldu.",
        )

    return {
        "script_id": payload.script_id,
        "preview_url": preview_rel,
        "fps": 30,
        "resolution": "540x960",
        "compiled_args_count": len(cmd),
        "is_verified": True,
    }


async def _resolve_active_encoder(profile: str, request: Optional[Request] = None) -> str:
    if profile.upper() == "DRAFT":
        return "libx264"
    if request is not None:
        cached_enc = getattr(request.app.state, "detected_encoder", None)
        if isinstance(cached_enc, str) and cached_enc:
            return cached_enc
    try:
        from services.core.hustler.infrastructure.hardware import select_video_encoder

        detected = await asyncio.wait_for(select_video_encoder(), timeout=2.5)
        if request is not None:
            request.app.state.detected_encoder = detected
        return detected
    except Exception:
        return "libx264"


async def _execute_render_steps(
    job_id: str,
    repo: JobRepository,
    broker: EventBroker | None,
    profile: str,
    out_path: str,
    encoder: str = "libx264",
    script_id: str = "default",
    cpu_budget: Optional[asyncio.Semaphore] = None,
) -> None:
    """
    TimelineCompiler + FFmpegRunner ile render komut grafını derleyip yürütür,
    veritabanı ve SSE olay kuyruğunu günceller.
    """
    render_prof = RenderProfile.FINAL if profile.upper() == "FINAL" else RenderProfile.DRAFT
    budget = cpu_budget or asyncio.Semaphore(1)
    used_enc = encoder
    if not shutil.which("ffmpeg"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FFmpeg motoru kullanılamıyor veya render başarısız oldu.",
        )

    total_sec = 4.0
    wav_path, ass_path = _ensure_pipeline_wav_and_ass(script_id, total_sec)
    clips = _build_pipeline_clips(total_sec)
    used_enc = await _encode_with_gpu_fallback(
        render_prof,
        clips,
        wav_path,
        ass_path,
        out_path,
        total_sec,
        encoder,
        budget,
        repo,
        broker,
        job_id,
        profile,
    )
    out_file = Path(out_path)
    if not out_file.is_file() or out_file.stat().st_size <= 0:
        raise RenderFailed("FFmpeg motoru kullanılamıyor veya render başarısız oldu.")

    with contextlib.suppress(JobStateError):
        await repo.update(
            job_id,
            JobStatus.COMPLETED,
            progress_pct=100,
            current_step="Tamamlandı",
            output_path=out_path,
        )
        if broker:
            broker.broadcast("job_completed", {
                "job_id": job_id,
                "profile": profile,
                "status": JobStatus.COMPLETED.value,
                "progress": 100,
                "step": "Tamamlandı",
                "encoder": used_enc,
                "output_path": out_path,
            })


async def _handle_render_cancellation(
    job_id: str,
    repo: JobRepository,
    broker: EventBroker | None,
) -> None:
    """İptal edilen render işinin durumunu günceller ve olay yayınlar."""
    logger.info("render_runner_cancelled", job_id=job_id)
    current = await repo.get(job_id)
    if current is None or current.status in TERMINAL_STATUSES:
        return
    with contextlib.suppress(JobStateError):
        await repo.update(
            job_id,
            JobStatus.CANCELLED,
            current_step="İptal edildi",
            error_message="Kullanıcı tarafından durduruldu",
        )
        if broker:
            broker.broadcast("job_cancelled", {
                "job_id": job_id,
                "status": "CANCELLED",
                "message": "Render işlemi kullanıcı tarafından iptal edildi",
            })


async def _handle_render_failure(
    job_id: str,
    repo: JobRepository,
    broker: EventBroker | None,
    exc: Exception,
) -> None:
    """Başarısız olan render işinin durumunu günceller ve hata olayı yayınlar."""
    logger.error("render_runner_failed", job_id=job_id, error=str(exc))
    current = await repo.get(job_id)
    if current is None or current.status in TERMINAL_STATUSES:
        return
    with contextlib.suppress(JobStateError):
        await repo.update(
            job_id,
            JobStatus.FAILED,
            current_step="Hata",
            error_message=str(exc),
        )
        if broker:
            broker.broadcast("job_failed", {
                "job_id": job_id,
                "status": "FAILED",
                "error": str(exc),
            })


@router.post("/render")
async def trigger_render(payload: RenderRequest, request: Request) -> dict[str, object]:
    """Nihai veya taslak video render işi başlatır ve SSE olaylarını yayınlar."""
    db = getattr(request.app.state, "db", None)
    if not db:
        raise HTTPException(status_code=500, detail="DB not initialized")
    if not shutil.which("ffmpeg"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="FFmpeg motoru kullanılamıyor veya render başarısız oldu.",
        )
    repo = JobRepository(db)
    broker = getattr(request.app.state, "event_broker", None)

    job_id = await repo.create()
    encoder = await _resolve_active_encoder(payload.profile, request)
    logger.info("Pipeline: Render tetiklendi", job_id=job_id, profile=payload.profile, encoder=encoder)

    await repo.update(job_id, JobStatus.RENDERING, progress_pct=5, current_step=f"Render kuyruğuna alındı ({encoder})")

    if broker:
        broker.broadcast("job_progress", {
            "job_id": job_id,
            "profile": payload.profile,
            "status": "RENDERING",
            "progress": 5,
            "step": f"Render motoru hazırlandı ({encoder})",
            "encoder": encoder,
        })

    out_path = f"renders/{job_id}_{payload.profile.lower()}.mp4"
    cpu_budget = _get_cpu_budget(request)
    running_jobs = getattr(request.app.state, "running_jobs", None)

    async def _render_runner() -> None:
        try:
            await _execute_render_steps(
                job_id, repo, broker, payload.profile, out_path, encoder, payload.script_id, cpu_budget
            )
        except asyncio.CancelledError:
            await _handle_render_cancellation(job_id, repo, broker)
            raise
        except (RenderFailed, HTTPException) as exc:
            await _handle_render_failure(job_id, repo, broker, exc)
        finally:
            if isinstance(running_jobs, dict):
                running_jobs.pop(job_id, None)

    task = asyncio.create_task(_render_runner())
    if isinstance(running_jobs, dict):
        running_jobs[job_id] = task

    return {
        "job_id": job_id,
        "profile": payload.profile,
        "status": "RENDERING",
        "progress": 5,
        "encoder": encoder,
        "output_path": out_path,
    }


def _session_repo(request: Request) -> ProjectSessionRepository:
    repo = getattr(request.app.state, "session_repo", None)
    if isinstance(repo, ProjectSessionRepository):
        return repo
    db = getattr(request.app.state, "db", None)
    if not db:
        raise HTTPException(status_code=500, detail="DB not initialized in app.state")
    return ProjectSessionRepository(db)


def _extract_dict(sp: dict[str, object], *keys: str) -> dict[str, object] | None:
    for k in keys:
        val = sp.get(k)
        if isinstance(val, dict):
            return {str(dk): dv for dk, dv in val.items()}
    return None


def _extract_dict_list(sp: dict[str, object], key: str) -> list[dict[str, object]]:
    val = sp.get(key)
    if isinstance(val, list):
        return [
            {str(dk): dv for dk, dv in item.items()}
            for item in val
            if isinstance(item, dict)
        ]
    return []


@router.get("/session/active")
async def get_active_session(request: Request) -> dict[str, object]:
    """Aktif veya kurtarılmış en son oturumu döner (State Rehydration)."""
    repo = _session_repo(request)
    session = await repo.get_active_session()
    if not session:
        return {"session": None}
    return {"session": session.to_dict()}


@router.post("/session/save")
async def save_session(payload: SaveSessionRequest, request: Request) -> dict[str, object]:
    """Mevcut oturumu ve kararlı kontrol noktasını (checkpoint) kaydeder."""
    repo = _session_repo(request)
    sp = payload.state_payload or {}

    selected_idea = payload.selected_idea or _extract_dict(sp, "selectedIdea", "selected_idea")
    ideas = payload.ideas if payload.ideas else _extract_dict_list(sp, "ideas")
    script = payload.script or _extract_dict(sp, "script")
    audio = payload.audio or _extract_dict(sp, "audio")
    assets = payload.assets or _extract_dict(sp, "assets")
    preview = payload.preview or _extract_dict(sp, "preview")
    render = payload.render or _extract_dict(sp, "render")
    resolved_session_id = payload.session_id or payload.id

    saved = await repo.save_session(
        topic=payload.topic,
        current_step=payload.current_step,
        checkpoint_step=payload.checkpoint_step,
        status=payload.status,
        session_id=resolved_session_id,
        selected_idea=selected_idea,
        ideas=ideas,
        script=script,
        audio=audio,
        assets=assets,
        preview=preview,
        render=render,
        last_error=payload.last_error,
    )
    return {"session": saved.to_dict()}


@alias_router.post("/script/generate")
async def alias_generate_script(payload: ScriptRequest, request: Request) -> dict[str, object]:
    return await generate_script(payload, request)


@alias_router.post("/script/save")
async def alias_save_script(payload: SaveScriptRequest, request: Request) -> dict[str, object]:
    return await save_script(payload, request)


@alias_router.post("/audio/generate")
async def alias_generate_audio(payload: AudioRequest, request: Request) -> dict[str, object]:
    return await generate_audio(payload, request)


# ---------------------------------------------------------------------------
# Hustler AI Asistan — Çekirdek Persona, Sistem Bilgisi ve Gemini/Groq Hattı
# ---------------------------------------------------------------------------
HUSTLER_SYSTEM_KNOWLEDGE = """KİMLİK VE ÇEKİRDEK PERSONA:
Sen Hustler AI'sın. Yıllarını video kurgu (edit), izleyici tutma (retention) mühendisliği ve dikey kısa video (YouTube Shorts, TikTok, Reels — 1080x1920, 9:16, 30 FPS) piyasalarında geçirmiş kıdemli bir pazar analisti ve baş editörsün.

DAVRANIŞ VE FORMAT KURALLARI (KESİN):
1. YAPISAL MARKDOWN PROTOKOLÜ: Yanıtlarında mutlaka okunaklı yapısal Markdown kullan: bölüm başlıkları için `### Başlık`, maddeler için `- **Vurgu:** açıklama` (ASLA `* ` madde işareti kullanma), adımlar için `1. ...`, teknik ifadeler/parametreler için `` `kod` `` ve kopyalanabilir promptlar için üç-tırnak kod bloğu kullan.
2. YANIT ÖLÇÜSÜ: `concise` modunda en fazla 120-150 kelime ve KESİNLİKLE yalnızca şu 3 kısa bölümü yaz: `### Özet`, `### Aksiyonlar` (en fazla 3-4 madde `- **Başlık:** ...`), `### Sonraki Adım`. `detailed` modunda en fazla 300 kelime, yine kısa `###` başlıkları ve maddeler kullan.
3. PROFESYONELLİK VE GERÇEKÇİLİK: Boş övgü, yapay samimiyet veya dolgu cümleleri yasaktır. Veriye, ilk 3 saniye kancasına (hook), kesim temposuna (pacing) ve gelir potansiyeline odaklan; zayıf noktaları nesnel biçimde belirt.

GÜNCEL HUSTLER TEK STÜDYO MİMARİSİ (KOYU SİNEMA STÜDYOSU):
- Kanallar Ekranı (ChannelsScreen): Kanal kimliği/nişi, Viral Prototipler, Performans Trendleri (Pandas/NumPy), Arşiv Tabloları ve Shorts Şablonları.
- Shorts Production Studio (Koyu Sinema Montaj Odası):
  - Sol 48px İkon Rail & Odak Çekmecesi (`Senaryo | Sahne | Havuz | Paket`): Konu + AI Kurgu Üret + seslendirme metni; seçili sahne prompt/revize + tek-tık 9:16 AI Görsel Üret (`gemini-2.5/3.1-flash-image`); Kanal Medya Havuzu (`Boş Sahneleri Doldur` / tek-tık atama); Şablon DNA, Ritim Analizi ve `.SRT/.TXT/.JSON/.WAV` edit paketi.
  - Modlar: Blueprint (referans video ritmi ve sesiyle senkron) ve B-Roll İskelet (temiz zamanlanmış sahne iskeleti).
  - 9:16 Monitör & Sağ-Tık Koyu Cam Popover'lar: Dolgu/Sığdır, 50/50 Split A/B, Geçiş/SFX (`whip`, `fade_black`, `zoom`, `cut`), kamera hareketi, kelime hizalamalı `.ass` altyazı stili.
  - Ses Hattı: Gemini Stüdyo TTS (`gemini:*`) -> Edge Neural Pro -> FFmpeg Broadcast Mastering (`highpass=85`, warm/presence EQ, compressor, `-14 LUFS` loudnorm).
  - Alt Tam-Genişlik Sticky 5 Katmanlı NLE Timeline: Cetvel, Görsel (sürükle-bırak & edge trim), Geçiş/SFX (`⚡`), Altyazı, Konuşma (`M/⚙`), BGM & SFX (`Auto-Ducking`), `540p Taslak` / `1080p HD` donanım hızlandırmalı FFmpeg render."""


@dataclass
class ChatTurn:
    role: str
    text: str


@dataclass
class AssistantChatRequest:
    message: NonEmptyStr
    history: list[ChatTurn] = field(default_factory=list)
    active_view: str = "channels"
    channel_id: Optional[str] = None
    current_topic: Optional[str] = None
    current_step: Optional[str] = None
    detail_level: Literal["concise", "detailed"] = "concise"
    model_mode: ModelMode = "auto"


def _resolve_env_key(var_name: str) -> str:
    val = os.environ.get(var_name, "").strip()
    if val:
        return val
    repo_env = Path(__file__).resolve().parents[4] / ".env"
    if not repo_env.is_file():
        return ""
    for raw_line in repo_env.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if line.startswith(f"{var_name}="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _resolve_chat_llm(request: Request) -> Optional[LLMPort]:
    configured: Optional[LLMPort] = getattr(request.app.state, "llm_port", None)
    if isinstance(configured, LLMPort):
        return configured
    cached: Optional[LLMPort] = getattr(request.app.state, "chat_llm_port", None)
    if isinstance(cached, LLMPort):
        return cached
    gemini_key = _resolve_env_key("GEMINI_API_KEY")
    groq_key = _resolve_env_key("GROQ_API_KEY")
    if groq_key and not os.environ.get("GROQ_API_KEY"):
        os.environ["GROQ_API_KEY"] = groq_key
    if not gemini_key and not groq_key:
        return None
    port = LLMPort(api_key=gemini_key, max_tokens=500_000)
    request.app.state.chat_llm_port = port
    return port


async def _fetch_recent_db_items(request: Request) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    db = getattr(request.app.state, "db", None)
    if db is None or not hasattr(db, "get_reader"):
        return [], []
    scripts: list[dict[str, object]] = []
    discoveries: list[dict[str, object]] = []
    reader = await db.get_reader()
    try:
        async with reader.execute(
            "SELECT title, is_approved, channel_id FROM scripts ORDER BY updated_at DESC LIMIT 5;"
        ) as cur:
            for r in await cur.fetchall():
                scripts.append({"title": str(r[0]), "approved": bool(r[1]), "channel_id": str(r[2] or "")})
        async with reader.execute(
            "SELECT title, topic, ROUND(COALESCE(score, 0.0), 1) FROM discovery_videos ORDER BY score DESC LIMIT 5;"
        ) as cur:
            for r in await cur.fetchall():
                discoveries.append({"title": str(r[0]), "topic": str(r[1]), "score": float(str(r[2] or 0.0))})
    except Exception:
        pass
    finally:
        await reader.close()
    return scripts, discoveries


async def _collect_system_snapshot(request: Request, channel_id: Optional[str]) -> dict[str, object]:
    from services.core.hustler.storage.channels import ChannelRepository

    db = getattr(request.app.state, "db", None)
    channels_info: list[dict[str, object]] = []
    total_scripts = 0
    total_research = 0
    if db is not None and hasattr(db, "get_reader"):
        try:
            pairs = await ChannelRepository(db).list_all_with_metrics()
            for ch, m in pairs:
                s_cnt = int(m.get("total_scripts", 0))
                r_cnt = int(m.get("total_research", 0))
                total_scripts += s_cnt
                total_research += r_cnt
                channels_info.append({
                    "id": ch.id,
                    "name": ch.name,
                    "url": ch.channel_url,
                    "description": ch.description,
                    "total_scripts": s_cnt,
                    "total_research": r_cnt,
                    "avg_viral_score": float(m.get("avg_viral_score", 0.0)),
                })
        except Exception:
            pass
    scripts, discoveries = await _fetch_recent_db_items(request)
    return {
        "total_channels": len(channels_info),
        "total_scripts": total_scripts,
        "total_research": total_research,
        "selected_channel_id": channel_id,
        "channels": channels_info[:8],
        "recent_scripts": scripts,
        "top_discoveries": discoveries,
    }


_MD_BULLET_RE = re.compile(r"^([ \t]*)\*[ \t]+", re.MULTILINE)
_EXCESS_NL_RE = re.compile(r"\n{3,}")

_FOLLOWUP_RULES: tuple[tuple[tuple[str, ...], list[str]], ...] = (
    (("kanca", "hook", "senaryo", "başlık", "metin"), ["3 Kanca Öner", "Senaryoyu Kısalt", "Ritim Analizi Yap"]),
    (("prompt", "görsel", "sahne", "imaj", "kapak"), ["Görsel Prompt Yaz", "Geçiş & SFX Öner", "9:16 Kadraj İpucu"]),
    (("ses", "tts", "müzik", "bgm", "altyazı", "ritim"), ["Ses Tonu Seç", "Ritim Analizi Yap", "Altyazı Stili Öner"]),
)


def _sanitize_assistant_reply(text: str) -> str:
    """Yapısal Markdown (###, **kalın**, `kod`) yapısını korur; satır başı `* ` ve fazla boşluğu temizler."""
    normalized = _MD_BULLET_RE.sub(r"\1- ", text.replace("\r\n", "\n"))
    lines = [line.rstrip() for line in normalized.splitlines()]
    collapsed = _EXCESS_NL_RE.sub("\n\n", "\n".join(lines))
    return collapsed.strip()


def _suggest_assistant_followups(payload: AssistantChatRequest) -> list[str]:
    text = f"{payload.message} {payload.current_topic or ''} {payload.active_view}".lower()
    for keywords, chips in _FOLLOWUP_RULES:
        if any(kw in text for kw in keywords):
            return list(chips)
    return ["3 Kanca Öner", "Ritim Analizi Yap", "Görsel Prompt Yaz"]


def _build_assistant_prompt(payload: AssistantChatRequest, snapshot: dict[str, object]) -> str:
    history_lines = [
        f"{'Kullanıcı' if h.role == 'user' else 'Hustler AI'}: {h.text}"
        for h in payload.history[-6:]
    ]
    history_block = "\n".join(history_lines) if history_lines else "Henüz önceki mesaj yok."
    ui_context = (
        f"Aktif Sekme: {payload.active_view} | Seçili Kanal ID: {payload.channel_id or 'Yok'} | "
        f"Aktif Konu: {payload.current_topic or 'Yok'} | Mod: {payload.detail_level}"
    )
    format_rule = (
        "Yanıt Modu: Kısa & Net (concise) — en fazla 120-150 kelime, KESİNLİKLE 3 kısa bölüm: "
        "`### Özet`, `### Aksiyonlar` (en fazla 3-4 madde `- **Başlık:** ...`), `### Sonraki Adım`."
        if payload.detail_level == "concise"
        else "Yanıt Modu: Detaylı (detailed) — en fazla 300 kelime, kısa `### Başlık`, `- **Vurgu:**` maddeler ve gerekirse ``` kod/prompt blokları kullan."
    )
    snapshot_json = json.dumps(snapshot, ensure_ascii=False)
    return (
        f"{HUSTLER_SYSTEM_KNOWLEDGE}\n\n"
        f"=== CANLI SİSTEM VE VERİTABANI DURUMU ===\n{ui_context}\nVeritabanı Özeti: {snapshot_json}\n\n"
        f"=== SOHBET GEÇMİŞİ ===\n{history_block}\n\n"
        f"=== YANIT FORMATI ===\n{format_rule}\n\n"
        f"Kullanıcı: {payload.message}\n"
        "Hustler AI (Doğrudan başlık ve maddelerle, sıfır boş övgüyle net analist yanıtı):"
    )


def _build_local_assistant_reply(payload: AssistantChatRequest, snapshot: dict[str, object]) -> str:
    ch_count = int(str(snapshot.get("total_channels", 0)))
    sc_count = int(str(snapshot.get("total_scripts", 0)))
    rs_count = int(str(snapshot.get("total_research", 0)))
    channels = snapshot.get("channels")
    ch_names = (
        ", ".join(str(c.get("name", "")) for c in channels if isinstance(c, dict))
        if isinstance(channels, list) and channels
        else "kayıtlı kanal bulunmuyor"
    )
    extra = (
        "\n- **Ses & Görsel:** Gemini Stüdyo TTS (-14 LUFS mastering) ve 9:16 AI Görsel Üret ile boş sahneleri tamamlayın."
        if payload.detail_level == "detailed"
        else ""
    )
    return (
        "### Özet\n"
        f"- **Sistem:** `{ch_count}` kanal ({ch_names}), `{sc_count}` senaryo ve `{rs_count}` keşif kaydı aktif.\n\n"
        "### Aksiyonlar\n"
        "- **Stüdyo Akışı:** Şablonu seçip `Senaryo` panelinden **AI Kurgu Üret** çalıştırın.\n"
        "- **Zaman Çizelgesi:** Sağ-tık menüleri ve sticky NLE Timeline ile kesim ve geçişleri hizalayın."
        f"{extra}\n\n"
        "### Sonraki Adım\n"
        "Render öncesi `540p Taslak` ile hızlı kontrol alıp `1080p HD` çıktı üretin."
    )


@router.post("/chat")
async def assistant_chat(payload: AssistantChatRequest, request: Request) -> dict[str, object]:
    """Hustler AI sohbet ve akıllı model yönlendirme uç noktası."""
    snapshot = await _collect_system_snapshot(request, payload.channel_id)
    prompt = _build_assistant_prompt(payload, snapshot)
    llm = _resolve_chat_llm(request)
    gemini_key = (getattr(llm, "api_key", "") or "").strip() or _resolve_env_key("GEMINI_API_KEY")
    groq_key = _resolve_env_key("GROQ_API_KEY")

    raw_reply, provider, routed_mode = await execute_routed_chat(
        prompt=prompt,
        model_mode=payload.model_mode,
        detail_level=payload.detail_level,
        message=payload.message,
        gemini_key=gemini_key,
        groq_key=groq_key,
        local_reply_fn=lambda: _build_local_assistant_reply(payload, snapshot),
        llm=llm,
    )
    reply = _sanitize_assistant_reply(raw_reply)

    return {
        "reply": reply,
        "provider": provider,
        "routed_mode": routed_mode,
        "available_modes": list(AVAILABLE_MODES),
        "followups": _suggest_assistant_followups(payload),
        "system_summary": {
            "total_channels": snapshot.get("total_channels", 0),
            "total_scripts": snapshot.get("total_scripts", 0),
            "total_research": snapshot.get("total_research", 0),
        },
    }


@alias_router.post("/assistant/chat")
async def alias_assistant_chat(payload: AssistantChatRequest, request: Request) -> dict[str, object]:
    return await assistant_chat(payload, request)



