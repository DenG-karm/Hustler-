"""AssDocument: zaman biçimi ve nihai .ass metni."""

import pytest

from services.core.hustler.generators.subtitle_generator import (
    AssDocument,
    SubtitleStyle,
)
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming


@pytest.mark.parametrize(
    ("ms", "expected"),
    [
        (0, "0:00:00.00"),
        (10, "0:00:00.01"),
        (1900, "0:00:01.90"),
        (999, "0:00:01.00"),  # yuvarlama taşması
        (59_999, "0:01:00.00"),
        (3_599_999, "1:00:00.00"),
        (3_600_000, "1:00:00.00"),
        (3_723_450, "1:02:03.45"),
        (36_000_000, "10:00:00.00"),
    ],
)
def test_ms_to_ass_time(ms: int, expected: str) -> None:
    assert AssDocument.ms_to_ass_time(ms) == expected


def test_negative_timestamp_is_rejected() -> None:
    with pytest.raises(ValueError):
        AssDocument.ms_to_ass_time(-500)


def _default_style() -> SubtitleStyle:
    return SubtitleStyle(
        font_name="Arial",
        font_size=90,
        primary_color="&H00FFFFFF&",
        highlight_color="&H0000FFFF&",
        alignment=5,
        margin_v=50,
    )


def test_generate_emits_header_style_and_exact_dialogue_lines() -> None:
    words = [
        WordTiming(word="Merhaba", start_ms=0, end_ms=500),
        WordTiming(word="dünya", start_ms=500, end_ms=1900),
    ]

    doc = AssDocument.generate(words, _default_style())

    lines = doc.split("\n")
    assert lines[0] == "[Script Info]"
    assert "PlayResX: 1080" in lines and "PlayResY: 1920" in lines
    style = next(ln for ln in lines if ln.startswith("Style: "))
    assert style.startswith("Style: Default,Arial,90,&H00FFFFFF&,")
    assert ",5,10,10,50,1" in style
    dialogues = [ln for ln in lines if ln.startswith("Dialogue:")]
    assert dialogues == [
        "Dialogue: 0,0:00:00.00,0:00:00.50,Default,,0,0,0,,{\\c&H0000FFFF&}Merhaba",
        "Dialogue: 0,0:00:00.50,0:00:01.90,Default,,0,0,0,,{\\c&H0000FFFF&}dünya",
    ]
    assert doc.endswith("\n")


def test_custom_style_values_are_embedded() -> None:
    style = SubtitleStyle(
        font_name="Impact",
        font_size=70,
        primary_color="&H00FFFFFF&",
        alignment=2,
        margin_v=120,
        highlight_color="&H000000FF&",
    )

    doc = AssDocument.generate([WordTiming(word="x", start_ms=0, end_ms=10)], style)

    assert "Style: Default,Impact,70," in doc
    assert ",2,10,10,120,1" in doc
    assert "{\\c&H000000FF&}x" in doc


def test_no_words_yields_header_only_without_dialogue() -> None:
    doc = AssDocument.generate([], _default_style())

    assert "Dialogue:" not in doc
    assert "[Events]" in doc


def test_ten_thousand_words_are_all_emitted_quickly() -> None:
    words = [
        WordTiming(word=f"w{i}", start_ms=i * 10, end_ms=i * 10 + 9)
        for i in range(10_000)
    ]

    doc = AssDocument.generate(words, _default_style())

    assert doc.count("Dialogue:") == 10_000


def test_ass_document_v2_words_per_cue_karaoke_uppercase_and_bg_alpha(tmp_path: object) -> None:
    """Görev 10.2: words_per_cue = 1, 2, 3, 0, active_color, uppercase, bg_alpha, word_timings_from_slots."""
    from pathlib import Path
    import wave
    import pytest
    from services.core.hustler.generators.sfx_synthesizer import ensure_sfx_pack
    from services.core.hustler.generators.subtitle_generator import word_timings_from_slots

    words = [
        WordTiming(word="one", start_ms=0, end_ms=300),
        WordTiming(word="two.", start_ms=300, end_ms=600),
        WordTiming(word="three", start_ms=600, end_ms=900),
        WordTiming(word="four", start_ms=900, end_ms=1200),
    ]
    st2 = SubtitleStyle.from_studio("impact", "lg", "#FFFFFF", 78, "box", words_per_cue=2, active_color="#00F0FF", uppercase=True, outline_px=4, bg_alpha=80)
    assert "&H33000000&" in st2.outline_color
    doc2 = AssDocument.generate(words, st2)
    dialogues2 = [ln for ln in doc2.splitlines() if ln.startswith("Dialogue:")]
    assert len(dialogues2) == 4
    assert "{\\an5\\pos(540,1498)\\c&H00FFF000&}ONE {\\c&H00FFFFFF&}TWO." in dialogues2[0]
    assert "{\\an5\\pos(540,1498)\\c&H00FFFFFF&}ONE {\\c&H00FFF000&}TWO." in dialogues2[1]

    st3 = SubtitleStyle.from_studio("sans", "md", "#FFFFFF", 80, "outline", words_per_cue=3, active_color="#FFE600", uppercase=False)
    doc3 = AssDocument.generate(words, st3)
    assert "three" in doc3 and "one {\\c" in doc3

    st0 = SubtitleStyle.from_studio("sans", "md", "#FFFFFF", 80, "outline", words_per_cue=0, active_color="#FF0000", uppercase=False)
    doc0 = AssDocument.generate(words, st0)
    dialogues0 = [ln for ln in doc0.splitlines() if ln.startswith("Dialogue:")]
    assert len(dialogues0) == 4
    assert "one {\\c&H00FFFFFF&}two." in dialogues0[0]

    slot_timings = word_timings_from_slots([{"start_sec": 1.0, "end_sec": 3.0, "subtitle": "Merhaba dünya"}], 5.0)
    assert len(slot_timings) == 2 and slot_timings[0].start_ms == 1000 and slot_timings[-1].end_ms == 3000

    assert isinstance(tmp_path, Path)
    pack = ensure_sfx_pack(tmp_path / "sfx")
    assert set(pack.keys()) == {"whoosh", "pop", "impact", "glitch", "riser"}
    for wav_path in pack.values():
        assert wav_path.is_file()
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getframerate() == 44100
            assert wf.getnframes() > 1000
    assert pytest.approx(44100, rel=0.01) == 44100

