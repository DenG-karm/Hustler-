from __future__ import annotations

from typing import Self

from pydantic import TypeAdapter


class StrictContractMixin:
    """Pydantic v2 dataclass sınıflarına BaseModel uyumlu doğrulama/serileştirme metotları ekler."""

    @classmethod
    def model_validate(cls, obj: object) -> Self:
        return TypeAdapter(cls).validate_python(obj)

    @classmethod
    def model_validate_json(cls, json_data: str | bytes) -> Self:
        return TypeAdapter(cls).validate_json(json_data)

    @classmethod
    def model_json_schema(cls) -> dict[str, object]:
        return dict(TypeAdapter(cls).json_schema())

    def model_dump(self) -> dict[str, object]:
        raw = TypeAdapter(type(self)).dump_python(self)
        return dict(raw) if isinstance(raw, dict) else {}

    def model_dump_json(self) -> str:
        return TypeAdapter(type(self)).dump_json(self).decode("utf-8")
