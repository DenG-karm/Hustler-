from pydantic import Field
from pydantic.dataclasses import dataclass

from services.core.hustler.contracts.base import StrictContractMixin
from services.core.hustler.domain.models.script import ScriptDoc
from services.core.hustler.domain.models.template import (
    AssetType,
    RecoveryStrategy,
    RenderConfig,
    SafeZone,
    SlotSpec,
    TemplateSpec,
)
from services.core.hustler.generators.subtitle_generator import SubtitleStyle
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
from services.core.hustler.validation.claims import ClaimReport

@dataclass
class VideoRecord(StrictContractMixin):
    id: str = Field(..., description="Unique video identifier")
    title: str = Field(..., description="Title of the video")
    duration: int = Field(..., description="Duration in seconds")

__all__ = [
    "VideoRecord",
    "ScriptDoc",
    "TemplateSpec",
    "RenderConfig",
    "SafeZone",
    "SlotSpec",
    "RecoveryStrategy",
    "AssetType",
    "SubtitleStyle",
    "WordTiming",
    "ClaimReport",
]
