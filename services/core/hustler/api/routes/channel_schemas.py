from __future__ import annotations

from dataclasses import field
from typing import Annotated, Literal, Optional

from fastapi import HTTPException, Request, status
from pydantic import Field, field_validator
from pydantic.dataclasses import dataclass

from services.core.hustler.api.routes.pipeline import StudioSubtitleStyle
from services.core.hustler.db import Database
from services.core.hustler.generators.timeline_compiler import clamp_clip_speed, clamp_crop_x, clamp_int_range
from services.core.hustler.infrastructure.edge_tts_adapter import EDGE_VOICES
from services.core.hustler.infrastructure.elevenlabs_voices import (
    FALLBACK_ELEVENLABS_VOICES,
    ElevenLabsVoiceSettingsPayload,
)
from services.core.hustler.infrastructure.gemini_tts_adapter import GEMINI_VOICES
from services.core.hustler.storage.channels import Channel, ChannelRepository

_VALID_LAYOUTS: frozenset[str] = frozenset({"fullscreen", "split_vertical", "center_overlay"})


def _norm_mode_opt(v: object) -> object:
    if v is None:
        return None
    s = str(v).strip()
    return "broll" if s in {"blueprint", "broll"} else v


def _norm_mode_req(v: object) -> object:
    s = str(v).strip()
    return "broll" if s in {"blueprint", "broll"} else v

ELEVENLABS_VOICES: list[dict[str, str]] = [
    {"voice_id": v["voice_id"], "name": v["name"]} for v in FALLBACK_ELEVENLABS_VOICES
]
STUDIO_VOICES: list[dict[str, str]] = [*GEMINI_VOICES, *EDGE_VOICES, *ELEVENLABS_VOICES]


def default_metrics() -> dict[str, int | float]:
    return {"total_scripts": 0, "total_research": 0, "avg_viral_score": 0.0}


def get_channel_repo(request: Request) -> ChannelRepository:
    repo = getattr(request.app.state, "channel_repo", None)
    if isinstance(repo, ChannelRepository):
        return repo
    db = getattr(request.app.state, "db", None)
    if not isinstance(db, Database):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Veritabanı başlatılmamış (DB not initialized in app.state)",
        )
    return ChannelRepository(db)


def to_channel_response(channel: Channel, metrics: dict[str, int | float]) -> ChannelResponse:
    """Kanalı ve hesaplanmış gerçek metriklerini ChannelResponse nesnesine dönüştürür."""
    merged = default_metrics()
    merged.update(metrics)
    return ChannelResponse(
        id=channel.id,
        name=channel.name,
        channel_url=channel.channel_url,
        description=channel.description,
        created_at=channel.created_at,
        metrics=merged,
        ai_summary=channel.ai_summary,
        ai_chat_json=channel.ai_chat_json,
    )


@dataclass
class ChannelCreateRequest:
    name: Annotated[str, Field(min_length=2, description="Kanal adı (en az 2 karakter)")]
    channel_url: Annotated[str, Field(min_length=1, description="Kanal URL adresi")]
    description: str = ""


@dataclass
class ChannelResponse:
    id: str
    name: str
    channel_url: str
    description: str
    created_at: float
    metrics: dict[str, int | float] = field(default_factory=default_metrics)
    ai_summary: str = ""
    ai_chat_json: str = "[]"


@dataclass
class ChannelUpdateRequest:
    ai_summary: Optional[str] = None
    ai_chat_json: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None


@dataclass
class AiChatStateRequest:
    channel_id: Optional[str] = None
    chat_json: str = "[]"


@dataclass
class TemplateAudioMixPayload:
    template: Annotated[int, Field(ge=0, le=100)] = 80
    voice: Annotated[int, Field(ge=0, le=100)] = 100
    speed: Annotated[float, Field(ge=0.5, le=2.0)] = 1.0
    bgm: Annotated[int, Field(ge=0, le=100)] = 35
    sfx: Annotated[int, Field(ge=0, le=100)] = 80
    duck_level: Annotated[float, Field(ge=0.1, le=0.8)] = 0.2
    suppress_vocals: bool = False
    bgm_offset_sec: float = 0.0
    bgm_fade_in: float = 0.4
    bgm_fade_out: float = 0.8


@dataclass
class TemplateSlotPayload:
    slot_id: str
    label: str
    media_type: str = "image"
    media_path: str = ""
    start_sec: float = 0.0
    end_sec: float = 5.0
    layout: str = "fullscreen"
    media_type_b: str = "image"
    media_path_b: str = ""
    prompt: str = ""
    directive: str = ""
    subtitle: str = ""
    fitMode: Optional[str] = "cover"
    transition: Optional[str] = "crossfade"
    motionEffect: Optional[str] = "zoom_in"
    keepTemplateAudio: Optional[bool] = True
    sfx: Optional[str] = "none"
    sfxVolume: Optional[float] = 0.8
    mediaOffsetSec: Optional[float] = 0.0
    reference_frame: Optional[str] = None
    cropX: int | float | None = 50
    source_start_sec: float = 0.0
    source_end_sec: float = 0.0
    scale: int | float | None = 100
    cropY: int | float | None = 50
    clipSpeed: float | int | None = 1.0
    clipVolume: int | float | None = 100
    visual_source: Optional[str] = None
    beat_role: Optional[str] = None

    @field_validator("cropX", "cropY", mode="before")
    @classmethod
    def _normalize_crop_xy(cls, v: object) -> int:
        return clamp_crop_x(v)

    @field_validator("scale", mode="before")
    @classmethod
    def _normalize_scale(cls, v: object) -> int:
        return clamp_int_range(v, 100, 220, 100)

    @field_validator("clipSpeed", mode="before")
    @classmethod
    def _normalize_clip_speed(cls, v: object) -> float:
        return clamp_clip_speed(v)

    @field_validator("clipVolume", mode="before")
    @classmethod
    def _normalize_clip_vol(cls, v: object) -> int:
        return clamp_int_range(v, 0, 150, 100)

    def __post_init__(self) -> None:
        self.cropX = clamp_crop_x(self.cropX)
        self.cropY = clamp_crop_x(self.cropY)
        self.scale = clamp_int_range(self.scale, 100, 220, 100)
        self.clipSpeed = clamp_clip_speed(self.clipSpeed)
        self.clipVolume = clamp_int_range(self.clipVolume, 0, 150, 100)


@dataclass
class TemplateCreateRequest:
    title: Annotated[str, Field(min_length=1)]
    base_video_path: str = ""
    duration_sec: float = 15.0
    slots: list[TemplateSlotPayload] = field(default_factory=list)
    narration_script: str = ""
    voice_id: str = ""
    mode: Optional[Literal["broll"]] = None
    audio_mix: Optional[TemplateAudioMixPayload] = None
    subtitle_style: Optional[StudioSubtitleStyle] = None
    has_original_audio: Optional[bool] = None
    auto_ducking: Optional[bool] = None
    bgm_path: str = ""
    template_dna: Optional[dict[str, object]] = None

    @field_validator("mode", mode="before")
    @classmethod
    def _v_mode(cls, v: object) -> object:
        return _norm_mode_opt(v)


@dataclass
class TemplateUpdateRequest:
    title: Optional[str] = None
    duration_sec: Optional[float] = None
    slots: Optional[list[TemplateSlotPayload]] = None
    narration_script: Optional[str] = None
    subtitle_cues: Optional[list[dict[str, object]]] = None
    voice_id: Optional[str] = None
    mode: Optional[Literal["broll"]] = None
    audio_mix: Optional[TemplateAudioMixPayload] = None
    subtitle_style: Optional[StudioSubtitleStyle] = None
    has_original_audio: Optional[bool] = None
    auto_ducking: Optional[bool] = None
    bgm_path: Optional[str] = None
    template_dna: Optional[dict[str, object]] = None
    transition: Optional[str] = None
    motionEffect: Optional[str] = None
    keepTemplateAudio: Optional[bool] = None
    subtitle: Optional[str] = None
    fitMode: Optional[str] = None

    @field_validator("mode", mode="before")
    @classmethod
    def _v_mode(cls, v: object) -> object:
        return _norm_mode_opt(v)


@dataclass
class TemplateAnalyzeRequest:
    topic: str = ""
    tone: str = "energetic"
    slot_count: Optional[int] = None


@dataclass
class TemplateTtsRequest:
    narration_script: Optional[str] = None
    voice_id: Optional[str] = None
    profile: str = "DRAFT"
    mode: Literal["broll"] = "broll"
    subtitle_style: Optional[StudioSubtitleStyle] = None
    original_audio: bool = True
    auto_ducking: bool = True
    template_volume: Annotated[int, Field(ge=0, le=100)] = 80
    voice_volume: Annotated[int, Field(ge=0, le=100)] = 100
    speed: Annotated[float, Field(ge=0.5, le=2.0)] = 1.0
    bgm_path: str = ""
    bgm_volume: Annotated[int, Field(ge=0, le=100)] = 35
    sfx_volume: Annotated[int, Field(ge=0, le=100)] = 80
    duck_level: Annotated[float, Field(ge=0.1, le=0.8)] = 0.2
    suppress_vocals: bool = False
    bgm_offset_sec: float = 0.0
    bgm_fade_in: float = 0.4
    bgm_fade_out: float = 0.8
    mask_source_caption: bool = False
    voice_settings: Optional[ElevenLabsVoiceSettingsPayload] = None

    @field_validator("mode", mode="before")
    @classmethod
    def _v_mode(cls, v: object) -> object:
        return _norm_mode_req(v)


@dataclass
class TemplateTtsOnlyRequest:
    narration_script: Optional[str] = None
    voice_id: Optional[str] = None
    subtitle_style: Optional[StudioSubtitleStyle] = None
    voice_settings: Optional[ElevenLabsVoiceSettingsPayload] = None


@dataclass
class MediaUploadRequest:
    filename: str
    content_base64: str = ""
    source_path: str = ""


@dataclass
class TemplateFromUrlRequest:
    url: Annotated[str, Field(min_length=5)]
    title: str = ""
    duration_sec: float = 18.0
    mode: Literal["broll"] = "broll"
    sensitivity: Literal["low", "normal", "high"] = "normal"
    extract_audio_stt: bool = True

    @field_validator("mode", mode="before")
    @classmethod
    def _v_mode(cls, v: object) -> object:
        return _norm_mode_req(v)


@dataclass
class ChannelProfileOverrideRequest:
    niche_label: Optional[str] = None
    content_style: Optional[str] = None
    audience: Optional[str] = None
    tone: Optional[str] = None
    niche_keywords: Optional[list[str]] = None
    visual_subject_en: Optional[str] = None


@dataclass
class SlotRegenerateRequest:
    slot_index: int = 0
    topic: str = ""
    instruction: str = ""


@dataclass
class SystemConfigUpdateRequest:
    gemini_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    elevenlabs_api_key: Optional[str] = None
    pexels_api_key: Optional[str] = None


@dataclass
class MediaAssetCreateRequest:
    asset_kind: Literal["broll_video", "broll_image", "bgm"]
    file_path: Annotated[str, Field(min_length=1)]
    label: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class TtsPreviewRequest:
    voice_id: str = "edge:tr-TR-EmelNeural"
    text: str = "Merhaba, bu ses Hustler Shorts stüdyosu için hazırlandı."
    voice_settings: Optional[ElevenLabsVoiceSettingsPayload] = None


@dataclass
class SlotImageGenerateRequest:
    slot_index: int = 0
    prompt: str = ""
    zone: Literal["a", "b"] = "a"
    save_to_pool: bool = True


@dataclass
class ChannelStyleDnaRequest:
    subtitle_style: StudioSubtitleStyle
    dominant_transition: str = "cut"
    transition_sequence: list[str] = field(default_factory=list)
    avg_cut_sec: float = 2.4
    sfx_pattern: list[str] = field(default_factory=list)
    pacing_label: str = "Hızlı"


@dataclass
class OriginalPrototypeRequest:
    prototype_title: Annotated[str, Field(min_length=1)]
    prototype_hook: str = ""
    source_channel: str = ""
    source_url: str = ""
    view_count: int = 0
    like_count: int = 0
    target_duration_sec: Optional[float] = None


@dataclass
class ReplaceSlotMediaRequest:
    query: str = ""


@dataclass
class PublishPackRequest:
    force_refresh: bool = False
