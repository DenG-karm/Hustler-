import pytest

from services.core.hustler.generators.subtitle_generator import (
    AssDocument,
    SubtitleStyle,
    hex_to_ass_color,
)
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming


def test_hex_to_ass_color_swaps_to_bgr() -> None:
    assert hex_to_ass_color("#FFE600") == "&H0000E6FF&"
    assert hex_to_ass_color("#102030") == "&H00302010&"


@pytest.mark.parametrize("bad", ["FFE60", "#GGGGGG", "#FFE6001", ""])
def test_hex_to_ass_color_rejects_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        hex_to_ass_color(bad)


def test_from_studio_box_mode() -> None:
    s = SubtitleStyle.from_studio("impact", "xl", "#FFE600", 80, "box")
    assert (s.font_name, s.font_size) == ("Impact", 112)
    assert s.highlight_color == s.primary_color == "&H0000E6FF&"
    assert s.border_style == 3 and s.outline == 14
    assert s.pos_y == 1536


def test_from_studio_outline_mode() -> None:
    s = SubtitleStyle.from_studio("sans", "sm", "#FFFFFF", 50, "outline")
    assert s.font_name == "Arial" and s.font_size == 60
    assert s.border_style == 1 and s.outline == 6
    assert s.pos_y == 960


def test_ass_document_applies_studio_position_and_border_style() -> None:
    style = SubtitleStyle.from_studio("serif", "md", "#00F0FF", 22, "box")
    doc = AssDocument.generate([WordTiming(word="merhaba", start_ms=0, end_ms=500)], style)
    assert "Georgia,76,&H00FFF000&" in doc
    assert ",0,0,3,14,0,5,10,10,50,1" in doc
    assert "{\\an5\\pos(540,422)\\c&H00FFF000&}merhaba" in doc


def test_default_style_output_has_no_position_override() -> None:
    doc = AssDocument.generate([WordTiming(word="x", start_ms=0, end_ms=10)], SubtitleStyle())
    assert "\\pos(" not in doc
    assert "{\\c&H0000FFFF&}x" in doc
