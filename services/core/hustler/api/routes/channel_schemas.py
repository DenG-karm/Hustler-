from __future__ import annotations

from dataclasses import field
from typing import Annotated, Literal, Optional

from fastapi import HTTPException, Request, status
from pydantic import Field
from pydantic.dataclasses import dataclass

from services.core.hustler.api.routes.pipeline import StudioSubtitleStyle
from services.core.hustler.db import Database
from services.core.hustler.storage.channels import Channel, ChannelRepository

_VALID_LAYOUTS: frozenset[str] = frozenset({"fullscreen", "split_vertical", "center_overlay"})

ELEVENLABS_VOICES: list[dict[str, str]] = [
    {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel — Dinamik & Net (Reels/Shorts)"},
    {"voice_id": "pNInz6obpgDQGcFmaJgB", "name": "Adam — Derin & Belgesel Tonu"},
    {"voice_id": "EXAVITQu4vr4xnSDxMaL", "name": "Bella — Akıcı & Hikaye Anlatıcı"},
    {"voice_id": "ErXwobaYiN019PkySvjV", "name": "Antoni — Enerjik & Hızlı Kurgu"},
]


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


@dataclass
class TemplateCreateRequest:
    title: Annotated[str, Field(min_length=1)]
    base_video_path: Annotated[str, Field(min_length=1)]
    duration_sec: float = 15.0
    slots: list[TemplateSlotPayload] = field(default_factory=list)
    narration_script: str = ""
    voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    mode: Optional[Literal["blueprint", "broll"]] = None
    audio_mix: Optional[TemplateAudioMixPayload] = None
    subtitle_style: Optional[StudioSubtitleStyle] = None
    has_original_audio: Optional[bool] = None
    auto_ducking: Optional[bool] = None
    bgm_path: str = ""
    template_dna: Optional[dict[str, object]] = None


@dataclass
class TemplateUpdateRequest:
    title: Optional[str] = None
    duration_sec: Optional[float] = None
    slots: Optional[list[TemplateSlotPayload]] = None
    narration_script: Optional[str] = None
    subtitle_cues: Optional[list[dict[str, object]]] = None
    voice_id: Optional[str] = None
    mode: Optional[Literal["blueprint", "broll"]] = None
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
    mode: Literal["blueprint", "broll"] = "blueprint"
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


@dataclass
class TemplateTtsOnlyRequest:
    narration_script: Optional[str] = None
    voice_id: Optional[str] = None
    subtitle_style: Optional[StudioSubtitleStyle] = None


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


@dataclass
class MediaAssetCreateRequest:
    asset_kind: Literal["broll_video", "broll_image", "bgm"]
    file_path: Annotated[str, Field(min_length=1)]
    label: str = ""
    tags: list[str] = field(default_factory=list)
