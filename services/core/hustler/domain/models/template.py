from enum import Enum
from pydantic import Field, field_validator
from pydantic.dataclasses import dataclass
from typing import Annotated, List, Optional

from services.core.hustler.contracts.base import StrictContractMixin

class RecoveryStrategy(str, Enum):
    CROP = "crop"
    PAD = "pad"
    SCALE = "scale"

class AssetType(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"

@dataclass
class SlotSpec(StrictContractMixin):
    slot_id: str
    expected_type: AssetType = AssetType.VIDEO
    required: bool = True
    aspect_ratio: Optional[str] = "9:16"
    description: str = ""

@dataclass
class SafeZone(StrictContractMixin):
    margin_top: Annotated[int, Field(description="Üst güvenlik marjı (piksel)")]
    margin_bottom: Annotated[int, Field(description="Alt güvenlik marjı (piksel)")]
    margin_left: Annotated[int, Field(description="Sol güvenlik marjı (piksel)")]
    margin_right: Annotated[int, Field(description="Sağ güvenlik marjı (piksel)")]

@dataclass
class RenderConfig(StrictContractMixin):
    width: int
    height: int
    fps: int
    bg_color: Annotated[str, Field(description="Arka plan rengi (HEX)")]
    safe_zone: SafeZone

    @field_validator("width")
    @classmethod
    def validate_width(cls, v: int) -> int:
        if v != 1080:
            raise ValueError("Sistem sadece dikey format destekler (width=1080)")
        return v

    @field_validator("height")
    @classmethod
    def validate_height(cls, v: int) -> int:
        if v != 1920:
            raise ValueError("Sistem sadece dikey format destekler (height=1920)")
        return v

    @field_validator("fps")
    @classmethod
    def validate_fps(cls, v: int) -> int:
        if v != 30:
            raise ValueError("Sistem sadece 30 FPS destekler")
        return v

@dataclass
class TemplateSpec(StrictContractMixin):
    """
    K-402: TemplateSpec Sözleşmesi
    Senaryoların uyması gereken katı şablon kurallarını tanımlar.
    Varsayılan (default) değerlere veya esnek (Any) tiplere asla izin verilmez.
    """
    name: Annotated[str, Field(min_length=3, description="Şablonun adı (En az 3 karakter olmalıdır).")]
    target_duration_sec: Annotated[int, Field(ge=15, le=180, description="Hedeflenen video süresi (15 saniye ile 180 saniye arasında olmalıdır).")]
    max_scenes: Annotated[int, Field(ge=1, le=10, description="Senaryodaki maksimum sahne sayısı (1 ile 10 arasında olmalıdır).")]
    allowed_tones: Annotated[List[str], Field(min_length=1, description="Kabul edilen anlatım tonları listesi (En az 1 ton içermelidir).")]
    render_config: RenderConfig
    recovery_strategy: RecoveryStrategy = Field(
        default=RecoveryStrategy.CROP,
        description="En-boy oranı uyuşmazlığında otomatik kurtarma stratejisi (crop, pad, scale)."
    )
    slots: Optional[List[SlotSpec]] = Field(
        default=None,
        description="Şablona ait tanımlı medya slotları."
    )
